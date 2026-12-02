"""Check-in online, boarding pass, bagasi tambahan, dan makanan.

Check-in butuh pernyataan barang bawaan, jadi hanya lewat tombol pengguna. Tambahan boleh
diusulkan agent, tetapi baru "dibayar" (simulasi) setelah pengguna mengonfirmasi.
"""

import secrets
from datetime import timedelta

from aftersales import _changeable
from bookings import BookingError, Bookings, _stamp

BAGGAGE_STEPS = (0, 5, 10, 15, 20)
MAX_EXTRA_BAGGAGE = 20  # kg per penumpang
BAGGAGE_PRICE = 40_000  # per kg
MEALS = {"nasi-goreng": ("Nasi goreng", 55_000), "vegetarian": ("Menu vegetarian", 50_000)}
PROPOSAL_MINUTES = 10


def check_in(bookings: Bookings, code: str, declare_safe: bool = False) -> dict:
    """Terbitkan boarding pass untuk semua penumpang. Bukan tool agent."""
    booking, _ = _changeable(bookings, code)  # lunas, belum diajukan batal, > 1 jam
    if booking["checked_in"]:
        return booking
    if not booking["checkin"]["open"]:
        raise BookingError(f"Check-in dibuka {booking['checkin']['opens_at']} waktu setempat")
    if declare_safe is not True:
        raise BookingError("Setujui pernyataan barang bawaan")
    issued = _stamp(bookings._now())
    with bookings.conn:
        bookings.conn.executemany(
            "INSERT INTO boarding_passes (code, seat, token, issued) VALUES (?, ?, ?, ?) "
            "ON CONFLICT (code, seat) DO NOTHING",
            [(booking["code"], s, secrets.token_urlsafe(12), issued) for s in booking["seats"]],
        )
        bookings.conn.execute("DELETE FROM seat_changes WHERE code = ?", (booking["code"],))
    return bookings.get(booking["code"])


def verify_pass(conn, content: str) -> dict:
    """Untuk petugas (admin): periksa isi QR boarding pass terhadap database."""
    parts = str(content).strip().split("|")
    if len(parts) != 4 or parts[0] != "FAWAZFLY":
        return {"valid": False, "reason": "Bukan QR boarding pass Fawaz Fly"}
    _, code, seat, token = parts
    row = conn.execute(
        "SELECT b.token, k.status, k.flight_id, p.name FROM boarding_passes b "
        "JOIN bookings k ON k.code = b.code "
        "JOIN passengers p ON p.booking_code = b.code AND p.seat = b.seat "
        "WHERE b.code = ? AND b.seat = ?",
        (code, seat),
    ).fetchone()
    if not row or not secrets.compare_digest(row[0].encode(), token.encode()):
        return {"valid": False, "reason": "Boarding pass tidak dikenal"}
    if row[1] != "paid":
        return {"valid": False, "reason": "Booking sudah tidak berlaku"}
    return {"valid": True, "code": code, "seat": seat, "flight_id": row[2], "name": row[3]}


def propose_extras(bookings: Bookings, code: str, seat: str, baggage_kg: int, meal: str) -> dict:
    """Simpan usulan tambahan untuk satu penumpang. Belum mengubah booking."""
    booking, _ = _changeable(bookings, code)
    seat, meal = str(seat).strip().upper(), str(meal or "").strip().lower()
    meal = "" if meal == "none" else meal
    if seat not in booking["seats"]:
        raise BookingError(f"Kursi {seat} tidak ada di booking ini")
    if not isinstance(baggage_kg, (int, float)) or baggage_kg not in BAGGAGE_STEPS:
        raise BookingError("Bagasi tambahan hanya 5, 10, 15, atau 20 kg")
    if meal and meal not in MEALS:
        raise BookingError(f"Pilihan makanan: {', '.join(MEALS)}")
    current = booking["extras"].get(seat, {"baggage_kg": 0, "meal": ""})
    if current["baggage_kg"] + baggage_kg > MAX_EXTRA_BAGGAGE:
        raise BookingError(f"Maksimal {MAX_EXTRA_BAGGAGE} kg tambahan per penumpang")
    if meal and current["meal"]:
        raise BookingError("Penumpang ini sudah memesan makanan")
    if not baggage_kg and not meal:
        raise BookingError("Pilih bagasi atau makanan")
    price = int(baggage_kg) * BAGGAGE_PRICE + (MEALS[meal][1] if meal else 0)
    expires = _stamp(bookings._now() + timedelta(minutes=PROPOSAL_MINUTES))
    with bookings.conn:
        bookings.conn.execute(
            "INSERT INTO extra_proposals (code, session_id, seat, baggage_kg, meal, price, expires) "
            "VALUES (?, ?, ?, ?, ?, ?, ?) ON CONFLICT (code) DO UPDATE SET "
            "session_id = excluded.session_id, seat = excluded.seat, "
            "baggage_kg = excluded.baggage_kg, meal = excluded.meal, "
            "price = excluded.price, expires = excluded.expires",
            (booking["code"], bookings.session_id, seat, int(baggage_kg), meal, price, expires),
        )
    return bookings.get(booking["code"])


def discard_extras(bookings: Bookings, code: str) -> dict:
    booking = bookings.get(code)
    with bookings.conn:
        bookings.conn.execute(
            "DELETE FROM extra_proposals WHERE code = ? AND session_id = ?",
            (booking["code"], bookings.session_id),
        )
    return bookings.get(booking["code"])


def confirm_extras(bookings: Bookings, code: str) -> dict:
    """Bayar usulan (simulasi). Hanya dipanggil dari tombol pengguna."""
    booking, _ = _changeable(bookings, code)
    pending = booking["pending_extras"]
    if not pending:
        raise BookingError("Usulan tambahan tidak ada atau sudah kedaluwarsa")
    conn, code = bookings.conn, booking["code"]
    with conn:
        claimed = conn.execute(  # satu usulan hanya bisa dibayar sekali
            "DELETE FROM extra_proposals WHERE code = ? AND session_id = ? AND seat = ? "
            "AND baggage_kg = ? AND meal = ?",
            (code, bookings.session_id, pending["seat"], pending["baggage_kg"], pending["meal"]),
        )
        if claimed.rowcount != 1:
            raise BookingError("Booking baru saja berubah. Ulangi permintaan.")
        conn.execute(
            "INSERT INTO extras (code, seat, baggage_kg, meal) VALUES (?, ?, ?, ?) "
            "ON CONFLICT (code, seat) DO UPDATE SET "
            "baggage_kg = extras.baggage_kg + excluded.baggage_kg, "
            "meal = CASE WHEN excluded.meal = '' THEN extras.meal ELSE excluded.meal END",
            (code, pending["seat"], pending["baggage_kg"], pending["meal"]),
        )
        conn.execute(
            "UPDATE bookings SET total = total + ? WHERE code = ?", (pending["price"], code)
        )
    return bookings.get(code)
