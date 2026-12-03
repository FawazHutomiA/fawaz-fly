"""Pekerjaan petugas: ringkasan, pembatalan, verifikasi boarding pass, akun, dan log audit.

Hak akses diperiksa pemanggil (main.py). Setiap perubahan dicatat di audit_log.
Peran hanya-baca (viewer) menerima data yang disamarkan.
"""

import json
from datetime import datetime, timedelta, timezone

import auth
import seats
from aftersales import resolve_cancellation
from bookings import BookingError, Bookings
from checkin import verify_pass
from delays import delay_of, set_delay
from schedule import local_now

DAYS_SHOWN = 3
MAX_BOOKINGS = 50
SEATS_PER_FLIGHT = len(seats.all_seats("business")) + len(seats.all_seats("economy"))


class OpsError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


def _now(now: datetime | None) -> datetime:
    return now or datetime.now(timezone.utc)


def record(conn, actor: str, action: str, target: str, detail: str = "",
           now: datetime | None = None) -> None:
    with conn:
        conn.execute(
            "INSERT INTO audit_log (created, actor, action, target, detail) VALUES (?, ?, ?, ?, ?)",
            (_now(now).strftime("%Y-%m-%dT%H:%M:%SZ"), actor, action, target, detail[:300]),
        )


def mask(value: str) -> str:
    return " ".join(word[0] + "***" for word in value.split())


def mask_code(code: str) -> str:
    return code[:2] + "****"


def overview(conn, readonly: bool, now: datetime | None = None) -> dict:
    Bookings(conn, "", now).release_expired()
    today = local_now("CGK", now).date()
    flights = [
        {
            "flight_id": flight_id, "date": day, "departs": departs, "origin": origin,
            "destination": destination, "taken": taken, "booked": booked,
            "capacity": SEATS_PER_FLIGHT,
        }
        for flight_id, day, departs, origin, destination, taken, booked in conn.execute(
            "SELECT f.id, f.date, f.departs, f.origin, f.destination, "
            "(SELECT COUNT(*) FROM taken_seats t WHERE t.flight_id = f.id), "
            "(SELECT COUNT(*) FROM taken_seats t WHERE t.flight_id = f.id "
            " AND t.booking_code IS NOT NULL) "
            "FROM flights f WHERE f.date >= ? AND f.date <= ? ORDER BY f.date, f.departs",
            (today.isoformat(), (today + timedelta(days=DAYS_SHOWN - 1)).isoformat()),
        )
    ]
    for flight in flights:
        flight["delay"] = delay_of(conn, flight["flight_id"])
    rows = conn.execute(
        "SELECT b.code, b.flight_id, b.seats, b.status, b.total, u.username, c.status, c.reason, "
        "(SELECT COUNT(*) FROM boarding_passes p WHERE p.code = b.code) "
        "FROM bookings b "
        "LEFT JOIN users u ON b.session_id = 'user:' || u.id "
        "LEFT JOIN cancel_requests c ON c.code = b.code "
        "WHERE b.status IN ('held', 'paid') OR c.status IS NOT NULL "
        "ORDER BY CASE WHEN c.status = 'open' THEN 0 ELSE 1 END, b.created DESC, b.code LIMIT ?",
        (MAX_BOOKINGS,),
    ).fetchall()
    bookings = []
    for code, flight_id, seat_list, status, total, owner, request, reason, passes in rows:
        names = [n for (n,) in conn.execute(
            "SELECT name FROM passengers WHERE booking_code = ? ORDER BY seat", (code,))]
        if readonly:
            names = [mask(n) for n in names]
            owner = mask(owner) if owner else None
            reason = "(disembunyikan)" if reason else None
        bookings.append(
            {
                "code": mask_code(code) if readonly else code,
                "flight_id": flight_id, "seats": json.loads(seat_list), "status": status,
                "total": total, "owner": owner, "passengers": names,
                "checked_in": passes > 0,
                "cancel_request": {"status": request, "reason": reason} if request else None,
            }
        )
    return {"flights": flights, "bookings": bookings, "readonly": readonly}


def decide_cancellation(conn, actor: str, code: str, approve: bool,
                        now: datetime | None = None) -> None:
    code = str(code).strip().upper()
    if not resolve_cancellation(conn, code, approve, _now(now)):
        raise OpsError(409, "Tidak ada pengajuan terbuka untuk booking itu")
    record(conn, actor, "setujui pembatalan" if approve else "tolak pembatalan", code, now=now)


def change_delay(conn, actor: str, flight_id: str, minutes: int, note: str,
                 now: datetime | None = None) -> None:
    try:
        flight_id = set_delay(conn, flight_id, minutes, note, now)
    except BookingError as e:
        raise OpsError(409, str(e)) from e
    action = "tetapkan delay" if minutes else "hapus delay"
    record(conn, actor, action, flight_id, f"{minutes} menit {note}".strip() if minutes else "", now)


def check_boarding_pass(conn, actor: str, content: str, now: datetime | None = None) -> dict:
    result = verify_pass(conn, str(content)[:200])
    target = f"{result['code']} {result['seat']}" if result["valid"] else "-"
    record(conn, actor, "verifikasi boarding pass", target,
           "sah" if result["valid"] else result["reason"], now=now)
    return result


def list_users(conn) -> dict:
    """Akun demo hanya dihitung, tidak didaftar satu per satu."""
    users, demo = [], 0
    for username, role, disabled in conn.execute(
        "SELECT username, role, disabled FROM users ORDER BY role, username"
    ):
        if username.startswith(auth.DEMO_PREFIX):
            demo += 1
        else:
            users.append({"username": username, "role": role, "disabled": bool(disabled)})
    return {"users": users, "demo_accounts": demo}


def create_staff(conn, actor: str, username: str, password: str, role: str) -> dict:
    if role not in ("staff", "admin"):
        raise OpsError(400, "Peran harus staff atau admin")
    if str(username).strip().lower().startswith(auth.DEMO_PREFIX):
        raise OpsError(400, "Awalan demo- dipakai untuk akun demo")
    user = auth.create_user(conn, username, password, role)
    record(conn, actor, "buat akun", user["username"], role)
    return {"username": user["username"], "role": user["role"]}


def set_user_disabled(conn, actor: str, username: str, disabled: bool) -> None:
    username = str(username).strip().lower()
    if username == actor:
        raise OpsError(400, "Anda tidak bisa menonaktifkan akun sendiri")
    if not auth.set_disabled(conn, username, disabled):
        raise OpsError(404, "Akun tidak ditemukan")
    record(conn, actor, "nonaktifkan akun" if disabled else "aktifkan akun", username)


def audit_entries(conn, limit: int = 100) -> list[dict]:
    rows = conn.execute(
        "SELECT created, actor, action, target, detail FROM audit_log "
        "ORDER BY created DESC LIMIT ?",
        (limit,),
    )
    return [dict(zip(("created", "actor", "action", "target", "detail"), r)) for r in rows]
