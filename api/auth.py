"""Akun, password, sesi login, peran, dan hak akses. Tidak bergantung pada FastAPI.

Tidak ada email atau data pribadi: cukup username dan password.
"""

import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone

from db import CONFLICT_ERRORS

ROLES = ("passenger", "staff", "admin")
PERMISSIONS = {
    "guest": {"browse"},
    "passenger": {"browse", "book"},
    "viewer": {"browse", "view_ops"},  # akun demo dashboard, hanya baca
    "staff": {"browse", "view_ops", "handle_requests"},
    "admin": {"browse", "view_ops", "handle_requests", "manage"},
}
USERNAME = re.compile(r"[a-z0-9_-]{3,20}")
MIN_PASSWORD, MAX_PASSWORD = 8, 72
SESSION_DAYS = 7
# Batas gagal login per 15 menit. Tidak ada batas global: dulu 100 kegagalan dari siapa pun
# mengunci login semua pengguna. Mengunci satu akun kini butuh banyak alamat IP berbeda.
MAX_FAILURES_PER_USER_IP = 5  # satu username dari satu IP (tebak password terarah)
MAX_FAILURES_PER_IP = 30  # satu IP ke banyak username (password spraying)
MAX_FAILURES_PER_USER = 30  # satu username dari banyak IP (brute force terdistribusi)
FAILURE_WINDOW = timedelta(minutes=15)
MAX_REGISTRATIONS_PER_DAY = 100
MAX_DEMO_PER_DAY = 100
DEMO_PREFIX = "demo-"
SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32}


class AuthError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


def allowed(role: str, permission: str) -> bool:
    return permission in PERMISSIONS.get(role, set())


def role_of(user: dict | None) -> str:
    return user["role"] if user else "guest"


def owner_of(user: dict | None, session_id: str) -> str:
    """Pemilik data: akun jika login, selain itu sesi browser."""
    return f"user:{user['id']}" if user else session_id


def _stamp(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _now(now: datetime | None) -> datetime:
    return now or datetime.now(timezone.utc)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, **SCRYPT)
    return f"scrypt${salt.hex()}${digest.hex()}"


def password_matches(password: str, stored: str) -> bool:
    _, salt, digest = stored.split("$")
    actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), **SCRYPT)
    return hmac.compare_digest(actual, bytes.fromhex(digest))


# Dipakai saat username tidak ada agar waktu respons tidak membocorkan keberadaan akun.
_DUMMY_HASH = hash_password(secrets.token_hex(16))


def _check_password(password: str) -> None:
    if not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
        raise AuthError(400, f"Password {MIN_PASSWORD} sampai {MAX_PASSWORD} karakter")


def _count(conn, kind: str, since: datetime, key: str | None = None) -> int:
    sql = "SELECT COUNT(*) FROM auth_events WHERE kind = ? AND created > ?"
    params = [kind, _stamp(since)]
    if key is not None:
        sql += " AND key = ?"
        params.append(key)
    return conn.execute(sql, params).fetchone()[0]


def _record(conn, kind: str, key: str, now: datetime) -> None:
    with conn:
        conn.execute("INSERT INTO auth_events VALUES (?, ?, ?)", (kind, key, _stamp(now)))


def create_user(conn, username: str, password: str, role: str, now: datetime | None = None) -> dict:
    """Dipakai skrip admin dan pendaftaran. Validasi peran dilakukan di sini."""
    username = str(username).strip().lower()
    if not USERNAME.fullmatch(username):
        raise AuthError(400, "Username 3-20 karakter: huruf kecil, angka, - atau _")
    _check_password(password)
    if role not in ROLES:
        raise AuthError(400, "Peran tidak dikenal")
    user_id = secrets.token_hex(12)
    try:
        with conn:
            conn.execute(
                "INSERT INTO users (id, username, password, role, created, disabled) "
                "VALUES (?, ?, ?, ?, ?, 0)",
                (user_id, username, hash_password(password), role, _stamp(_now(now))),
            )
    except CONFLICT_ERRORS as e:
        raise AuthError(409, "Username sudah dipakai") from e
    return {"id": user_id, "username": username, "role": role}


def register(conn, username: str, password: str, now: datetime | None = None) -> dict:
    """Pendaftaran publik: selalu penumpang."""
    now = _now(now)
    if str(username).strip().lower().startswith(DEMO_PREFIX):
        raise AuthError(400, "Awalan demo- dipakai untuk akun demo")
    if _count(conn, "register", now - timedelta(days=1)) >= MAX_REGISTRATIONS_PER_DAY:
        raise AuthError(429, "Pendaftaran hari ini sudah penuh. Coba lagi besok.")
    user = create_user(conn, username, password, "passenger", now)
    _record(conn, "register", user["username"], now)
    return user


def demo_account(conn, now: datetime | None = None) -> dict:
    """Akun penumpang sekali klik untuk pengunjung demo. Passwordnya acak dan tidak diberikan."""
    now = _now(now)
    if _count(conn, "demo", now - timedelta(days=1)) >= MAX_DEMO_PER_DAY:
        raise AuthError(429, "Kuota akun demo hari ini habis. Silakan daftar.")
    name = DEMO_PREFIX + secrets.token_hex(4)
    user = create_user(conn, name, secrets.token_urlsafe(24), "passenger", now)
    _record(conn, "demo", name, now)
    return user


def demo_viewer(conn, now: datetime | None = None) -> dict:
    """Akun dashboard hanya-baca. Peran dasarnya penumpang, jadi jika tanda hanya-baca hilang
    akun ini tidak pernah naik menjadi petugas."""
    user = demo_account(conn, now)
    with conn:
        conn.execute("INSERT INTO readonly_users (user_id) VALUES (?)", (user["id"],))
    return {**user, "role": "viewer"}


def _effective_role(conn, user_id: str, role: str) -> str:
    readonly = conn.execute("SELECT 1 FROM readonly_users WHERE user_id = ?", (user_id,)).fetchone()
    return "viewer" if readonly else role


def _failure_keys(username: str, ip: str) -> dict[str, tuple[str, int]]:
    """Jenis event -> (kunci, batas). Satu kegagalan dicatat di ketiganya."""
    return {
        "failure_pair": (f"{username}|{ip}", MAX_FAILURES_PER_USER_IP),
        "failure_ip": (ip, MAX_FAILURES_PER_IP),
        "failure": (username, MAX_FAILURES_PER_USER),
    }


def authenticate(
    conn, username: str, password: str, now: datetime | None = None, *, ip: str = "unknown"
) -> dict:
    """ip berasal dari server (lihat client_ip di main.py), bukan dari isi permintaan."""
    now = _now(now)
    username = str(username).strip().lower()[:40]
    ip = str(ip)[:64] or "unknown"
    keys = _failure_keys(username, ip)
    window = now - FAILURE_WINDOW
    if any(_count(conn, kind, window, key) >= limit for kind, (key, limit) in keys.items()):
        raise AuthError(429, "Terlalu banyak percobaan. Coba lagi dalam 15 menit.")
    row = conn.execute(
        "SELECT id, password, role, disabled FROM users WHERE username = ?", (username,)
    ).fetchone()
    valid = password_matches(str(password)[:MAX_PASSWORD], row[1] if row else _DUMMY_HASH)
    if not row or not valid or row[3] or len(str(password)) > MAX_PASSWORD:
        with conn:
            for kind, (key, _) in keys.items():
                conn.execute("INSERT INTO auth_events VALUES (?, ?, ?)", (kind, key, _stamp(now)))
        raise AuthError(401, "Username atau password salah")
    return {"id": row[0], "username": username, "role": _effective_role(conn, row[0], row[2])}


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(conn, user_id: str, now: datetime | None = None) -> str:
    """Kembalikan token untuk cookie; database hanya menyimpan hash-nya."""
    now = _now(now)
    token = secrets.token_urlsafe(32)
    with conn:
        conn.execute("DELETE FROM auth_sessions WHERE expires <= ?", (_stamp(now),))
        conn.execute(
            "INSERT INTO auth_sessions (token, user_id, expires) VALUES (?, ?, ?)",
            (_token_hash(token), user_id, _stamp(now + timedelta(days=SESSION_DAYS))),
        )
    return token


def user_for(conn, token: str | None, now: datetime | None = None) -> dict | None:
    if not token or len(token) > 100:
        return None
    row = conn.execute(
        "SELECT u.id, u.username, u.role FROM auth_sessions s JOIN users u ON u.id = s.user_id "
        "WHERE s.token = ? AND s.expires > ? AND u.disabled = 0",
        (_token_hash(token), _stamp(_now(now))),
    ).fetchone()
    if not row:
        return None
    return {"id": row[0], "username": row[1], "role": _effective_role(conn, row[0], row[2])}


def end_session(conn, token: str | None) -> None:
    if token:
        with conn:
            conn.execute("DELETE FROM auth_sessions WHERE token = ?", (_token_hash(token),))


def set_password(conn, username: str, password: str) -> bool:
    """Ganti password dan keluarkan semua sesi akun itu."""
    _check_password(password)
    username = username.strip().lower()
    with conn:
        changed = conn.execute(
            "UPDATE users SET password = ? WHERE username = ?", (hash_password(password), username)
        )
        conn.execute(
            "DELETE FROM auth_sessions WHERE user_id IN (SELECT id FROM users WHERE username = ?)",
            (username,),
        )
    return changed.rowcount == 1


def set_disabled(conn, username: str, disabled: bool) -> bool:
    username = username.strip().lower()
    with conn:
        changed = conn.execute(
            "UPDATE users SET disabled = ? WHERE username = ?", (int(disabled), username)
        )
        if disabled:
            conn.execute(
                "DELETE FROM auth_sessions WHERE user_id IN "
                "(SELECT id FROM users WHERE username = ?)",
                (username,),
            )
    return changed.rowcount == 1


def claim_guest_bookings(conn, guest_session: str, user: dict) -> None:
    """Booking yang dibuat browser ini sebelum ada akun dipindahkan ke akun penumpang."""
    if user["role"] != "passenger" or not guest_session:
        return
    owner = owner_of(user, guest_session)
    with conn:
        conn.execute("UPDATE bookings SET session_id = ? WHERE session_id = ?", (owner, guest_session))
        conn.execute(
            "UPDATE booking_access SET session_id = ? WHERE session_id = ? AND code NOT IN "
            "(SELECT code FROM booking_access WHERE session_id = ?)",
            (owner, guest_session, owner),
        )
