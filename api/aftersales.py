"""Kelola booking: buka dengan kode dan nama belakang, ganti kursi, ajukan pembatalan.

Perubahan pada booking lunas selalu dua langkah: usulan (boleh oleh agent), lalu konfirmasi
lewat tombol pengguna. Pembatalan hanya bisa diputuskan admin.
"""

import json
from datetime import datetime, timedelta

import seats
from bookings import BookingError, Bookings, _stamp
from db import CONFLICT_ERRORS
from schedule import local_now

CHANGE_MINUTES = 10  # masa berlaku usulan ganti kursi
CHANGE_CUTOFF = timedelta(hours=1)  # sebelum berangkat
MAX_LOOKUPS_PER_SESSION = 10  # per jam
MAX_LOOKUPS_TOTAL = 200  # per jam, semua pengunjung; menghambat tebak-tebakan kode
NOT_FOUND = "Kode booking atau nama belakang tidak cocok"


def lookup(bookings: Bookings, code: str, last_name: str) -> dict:
    """Beri sesi ini akses ke booking lunas jika kode dan nama belakang cocok."""
    conn, session = bookings.conn, bookings.session_id
    since = _stamp(bookings._now() - timedelta(hours=1))
    count = "SELECT COUNT(*) FROM lookup_attempts WHERE created > ?"
    mine = conn.execute(count + " AND session_id = ?", (since, session)).fetchone()[0]
    if mine >= MAX_LOOKUPS_PER_SESSION or conn.execute(count, (since,)).fetchone()[0] >= MAX_LOOKUPS_TOTAL:
        raise BookingError("Terlalu banyak percobaan. Coba lagi dalam satu jam.")
    with conn:  # dicatat sebelum dicek, termasuk percobaan yang gagal
        conn.execute("INSERT INTO lookup_attempts VALUES (?, ?)", (session, _stamp(bookings._now())))

    code = str(code).strip().upper()
    wanted = str(last_name).strip().casefold()
    names = conn.execute(
        "SELECT p.name FROM passengers p JOIN bookings b ON b.code = p.booking_code "
        "WHERE b.code = ? AND b.status IN ('paid', 'cancelled')",
        (code,),
    ).fetchall()
    if not wanted or wanted not in {name.split()[-1].casefold() for (name,) in names}:
        raise BookingError(NOT_FOUND)  # pesan sama untuk kode salah dan nama salah
    with conn:
        conn.execute(
            "INSERT INTO booking_access (session_id, code) VALUES (?, ?) "
            "ON CONFLICT (session_id, code) DO NOTHING",
            (session, code),
        )
    return bookings.get(code)


def _changeable(bookings: Bookings, code: str) -> tuple[dict, int]:
    """Booking lunas yang masih boleh diubah, beserta tarif dasar penerbangannya."""
    booking = bookings.get(code)
    if booking["status"] != "paid":
        raise BookingError("Hanya booking yang sudah dibayar yang bisa diubah")
    if booking["cancel_request"] and booking["cancel_request"]["status"] == "open":
        raise BookingError("Pembatalan sedang diproses admin")
    origin, fare = bookings.conn.execute(
        "SELECT origin, base_fare FROM flights WHERE id = ?", (booking["flight_id"],)
    ).fetchone()
    departure = datetime.strptime(f"{booking['date']} {booking['departs']}", "%Y-%m-%d %H:%M")
    now = local_now(origin, bookings._now()).replace(tzinfo=None)
    if departure - now < CHANGE_CUTOFF:
        raise BookingError("Perubahan ditutup 1 jam sebelum keberangkatan")
    return booking, fare


def _refuse_if_checked_in(booking: dict) -> None:
    if booking["checked_in"]:
        raise BookingError("Kursi tidak bisa diganti setelah check-in")


def propose_seat_change(bookings: Bookings, code: str, old_seat: str, new_seat: str) -> dict:
    """Simpan usulan. Kursi baru belum ditahan dan booking belum berubah."""
    booking, fare = _changeable(bookings, code)
    _refuse_if_checked_in(booking)
    old = str(old_seat).strip().upper()
    new = seats.seat_info(str(new_seat), fare)
    if old not in booking["seats"]:
        raise BookingError(f"Kursi {old} tidak ada di booking ini")
    if not new:
        raise BookingError("Kursi baru tidak ada di pesawat ini")
    taken = bookings.conn.execute(
        "SELECT 1 FROM taken_seats WHERE flight_id = ? AND seat = ?",
        (booking["flight_id"], new["seat"]),
    ).fetchone()
    if taken:
        raise BookingError(f"Kursi {new['seat']} sudah terisi")
    extra = max(0, new["price"] - seats.seat_info(old, fare)["price"])  # selisih turun hangus
    expires = _stamp(bookings._now() + timedelta(minutes=CHANGE_MINUTES))
    with bookings.conn:
        bookings.conn.execute(
            "INSERT INTO seat_changes (code, session_id, old_seat, new_seat, extra, expires) "
            "VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT (code) DO UPDATE SET "
            "session_id = excluded.session_id, old_seat = excluded.old_seat, "
            "new_seat = excluded.new_seat, extra = excluded.extra, expires = excluded.expires",
            (booking["code"], bookings.session_id, old, new["seat"], extra, expires),
        )
    return bookings.get(booking["code"])


def discard_seat_change(bookings: Bookings, code: str) -> dict:
    booking = bookings.get(code)
    with bookings.conn:
        bookings.conn.execute(
            "DELETE FROM seat_changes WHERE code = ? AND session_id = ?",
            (booking["code"], bookings.session_id),
        )
    return bookings.get(booking["code"])


def confirm_seat_change(bookings: Bookings, code: str, accept_exit_row: bool = False) -> dict:
    """Terapkan usulan. Hanya dipanggil dari tombol pengguna, bukan oleh agent."""
    booking, _ = _changeable(bookings, code)
    _refuse_if_checked_in(booking)
    change = booking["pending_change"]
    if not change:
        raise BookingError("Usulan ganti kursi tidak ada atau sudah kedaluwarsa")
    if change["exit_row"] and accept_exit_row is not True:
        raise BookingError("Setujui syarat kursi pintu darurat")
    old, new, code = change["old_seat"], change["new_seat"], booking["code"]
    new_seats = [new if s == old else s for s in booking["seats"]]
    conn = bookings.conn
    try:
        with conn:  # semua berhasil atau tidak sama sekali
            claimed = conn.execute(
                "DELETE FROM seat_changes WHERE code = ? AND session_id = ? "
                "AND old_seat = ? AND new_seat = ?",
                (code, bookings.session_id, old, new),
            )
            released = conn.execute(
                "DELETE FROM taken_seats WHERE booking_code = ? AND seat = ?", (code, old)
            )
            if claimed.rowcount != 1 or released.rowcount != 1:
                raise BookingError("Booking baru saja berubah. Ulangi permintaan.")
            conn.execute(
                "INSERT INTO taken_seats (flight_id, seat, booking_code) VALUES (?, ?, ?)",
                (booking["flight_id"], new, code),
            )
            conn.execute(
                "UPDATE passengers SET seat = ? WHERE booking_code = ? AND seat = ?",
                (new, code, old),
            )
            conn.execute(
                "UPDATE bookings SET seats = ?, total = total + ? WHERE code = ?",
                (json.dumps(new_seats), change["extra"], code),
            )
    except CONFLICT_ERRORS as e:
        raise BookingError("Kursi baru saja diambil orang lain. Pilih kursi lain.") from e
    return bookings.get(code)


def request_cancellation(bookings: Bookings, code: str, reason: str) -> dict:
    booking, _ = _changeable(bookings, code)
    reason = " ".join(str(reason).split())[:300]
    if len(reason) < 3:
        raise BookingError("Tuliskan alasan pembatalan")
    with bookings.conn:
        bookings.conn.execute(
            "INSERT INTO cancel_requests (code, reason, status, created) VALUES (?, ?, 'open', ?) "
            "ON CONFLICT (code) DO UPDATE SET reason = excluded.reason, status = 'open', "
            "created = excluded.created, resolved = NULL",
            (booking["code"], reason, _stamp(bookings._now())),
        )
        bookings.conn.execute("DELETE FROM seat_changes WHERE code = ?", (booking["code"],))
    return bookings.get(booking["code"])


def open_requests(conn) -> list[tuple]:
    """Untuk admin."""
    return conn.execute(
        "SELECT c.code, b.flight_id, b.seats, b.total, c.reason, c.created "
        "FROM cancel_requests c JOIN bookings b ON b.code = c.code "
        "WHERE c.status = 'open' ORDER BY c.created"
    ).fetchall()


def resolve_cancellation(conn, code: str, approve: bool, now: datetime) -> bool:
    """Keputusan admin. Jika disetujui, kursi dilepas dan booking dibatalkan."""
    code = code.strip().upper()
    with conn:
        decided = conn.execute(
            "UPDATE cancel_requests SET status = ?, resolved = ? WHERE code = ? AND status = 'open'",
            ("approved" if approve else "rejected", _stamp(now), code),
        )
        if decided.rowcount != 1:
            return False
        if approve:
            conn.execute("DELETE FROM taken_seats WHERE booking_code = ?", (code,))
            conn.execute("DELETE FROM boarding_passes WHERE code = ?", (code,))
            conn.execute("DELETE FROM extra_proposals WHERE code = ?", (code,))
            conn.execute("DELETE FROM reschedule_proposals WHERE code = ?", (code,))
            conn.execute("UPDATE bookings SET status = 'cancelled' WHERE code = ?", (code,))
    return True
