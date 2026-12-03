"""Keterlambatan penerbangan dan jadwal ulang.

Admin menetapkan delay. Penumpang terdampak boleh pindah penerbangan tanpa biaya: agent atau
panel hanya mengusulkan, perpindahan terjadi setelah pengguna menekan tombol konfirmasi.
Jadwal check-in dan batas perubahan lain tetap mengikuti jadwal semula.
"""

import json
from datetime import date, datetime, timedelta, timezone

import seats
from bookings import BookingError, Bookings, _stamp
from db import CONFLICT_ERRORS
from schedule import local_now

MIN_RESCHEDULE_DELAY = 60  # menit
MAX_DELAY = 720
SEARCH_DAYS = 2  # setelah tanggal semula
NOTICE = timedelta(hours=1)  # penerbangan pengganti paling cepat
PROPOSAL_MINUTES = 10
MAX_OPTIONS = 5


def delay_of(conn, flight_id: str) -> dict | None:
    row = conn.execute(
        "SELECT d.minutes, d.note, f.date, f.departs FROM flight_delays d "
        "JOIN flights f ON f.id = d.flight_id WHERE d.flight_id = ?",
        (flight_id,),
    ).fetchone()
    if not row:
        return None
    minutes, note, day, departs = row
    moved = datetime.strptime(f"{day} {departs}", "%Y-%m-%d %H:%M") + timedelta(minutes=minutes)
    return {"minutes": minutes, "note": note, "new_departs": f"{moved:%Y-%m-%d %H:%M}"}


def set_delay(conn, flight_id: str, minutes: int, note: str, now: datetime | None = None) -> str:
    """Untuk admin. minutes = 0 menghapus delay. Mengembalikan flight_id yang dinormalkan."""
    flight_id = str(flight_id).strip().upper()
    if not conn.execute("SELECT 1 FROM flights WHERE id = ?", (flight_id,)).fetchone():
        raise BookingError("Penerbangan tidak ditemukan")
    if not isinstance(minutes, int) or not (minutes == 0 or 15 <= minutes <= MAX_DELAY):
        raise BookingError(f"Delay 15 sampai {MAX_DELAY} menit, atau 0 untuk menghapus")
    note = " ".join(str(note).split())[:200]
    updated = _stamp(now or datetime.now(timezone.utc))
    with conn:
        conn.execute("DELETE FROM reschedule_proposals WHERE flight_id = ?", (flight_id,))
        if minutes == 0:
            conn.execute("DELETE FROM flight_delays WHERE flight_id = ?", (flight_id,))
        else:
            conn.execute(
                "INSERT INTO flight_delays (flight_id, minutes, note, updated) VALUES (?, ?, ?, ?) "
                "ON CONFLICT (flight_id) DO UPDATE SET minutes = excluded.minutes, "
                "note = excluded.note, updated = excluded.updated",
                (flight_id, minutes, note, updated),
            )
    return flight_id


def _eligible(bookings: Bookings, code: str) -> dict:
    """Booking lunas pada penerbangan yang delay cukup lama dan belum terlambat untuk pindah."""
    booking = bookings.get(code)
    if booking["status"] != "paid":
        raise BookingError("Hanya booking yang sudah dibayar yang bisa dijadwal ulang")
    if booking["cancel_request"] and booking["cancel_request"]["status"] == "open":
        raise BookingError("Pembatalan sedang diproses admin")
    delay = booking["delay"]
    if not delay or delay["minutes"] < MIN_RESCHEDULE_DELAY:
        raise BookingError(
            f"Jadwal ulang gratis hanya untuk delay minimal {MIN_RESCHEDULE_DELAY} menit"
        )
    moved = datetime.strptime(delay["new_departs"], "%Y-%m-%d %H:%M")
    _, now = bookings.departure(booking)
    if moved - now < NOTICE:
        raise BookingError("Sudah terlalu dekat dengan keberangkatan untuk dijadwal ulang")
    return booking


def assign_seats(wanted: list[str], taken: set[str]) -> list[str] | None:
    """Kursi pengganti, urut sesuai kursi lama: nomor sama jika kosong, jika tidak kursi di
    kabin yang sama (posisi sama diutamakan, bukan pintu darurat)."""
    chosen: list[str] = []
    keep = {s for s in wanted if s not in taken}
    for old in wanted:
        if old in keep:
            chosen.append(old)
            continue
        info = seats.seat_info(old, 0)
        candidates = [
            s for s in seats.all_seats(info["cabin"])
            if s not in taken and s not in chosen and s not in keep
            and int(s[:-1]) not in seats.EXIT_ROWS
        ]
        if not candidates:
            return None
        same = [s for s in candidates if seats.seat_info(s, 0)["position"] == info["position"]]
        chosen.append((same or candidates)[0])
    return chosen


def _taken(conn, flight_id: str) -> set[str]:
    rows = conn.execute("SELECT seat FROM taken_seats WHERE flight_id = ?", (flight_id,))
    return {seat for (seat,) in rows}


def _options(bookings: Bookings, booking: dict) -> list[dict]:
    bookings.release_expired()
    conn = bookings.conn
    last = date.fromisoformat(booking["date"]) + timedelta(days=SEARCH_DAYS)
    earliest = local_now(booking["origin"], bookings._now()) + NOTICE
    rows = conn.execute(
        "SELECT f.id, f.date, f.departs, f.arrives FROM flights f "
        "WHERE f.origin = ? AND f.destination = ? AND f.id <> ? AND f.date >= ? AND f.date <= ? "
        "AND NOT EXISTS (SELECT 1 FROM flight_delays d WHERE d.flight_id = f.id) "
        "ORDER BY f.date, f.departs",
        (booking["origin"], booking["destination"], booking["flight_id"],
         booking["date"], last.isoformat()),
    ).fetchall()
    options = []
    for flight_id, day, departs, arrives in rows:
        if f"{day} {departs}" < f"{earliest:%Y-%m-%d %H:%M}":
            continue
        assigned = assign_seats(booking["seats"], _taken(conn, flight_id))
        if assigned:
            options.append(
                {"flight_id": flight_id, "date": day, "departs": departs, "arrives": arrives,
                 "seats": assigned}
            )
    return options[:MAX_OPTIONS]


def options(bookings: Bookings, code: str) -> dict:
    booking = _eligible(bookings, code)
    return {"code": booking["code"], "current_seats": booking["seats"],
            "options": _options(bookings, booking)}


def propose(bookings: Bookings, code: str, flight_id: str) -> dict:
    booking = _eligible(bookings, code)
    wanted = str(flight_id).strip().upper()
    option = next((o for o in _options(bookings, booking) if o["flight_id"] == wanted), None)
    if not option:
        raise BookingError("Penerbangan itu bukan pilihan pengganti yang tersedia")
    expires = _stamp(bookings._now() + timedelta(minutes=PROPOSAL_MINUTES))
    with bookings.conn:
        bookings.conn.execute(
            "INSERT INTO reschedule_proposals (code, session_id, flight_id, seats, expires) "
            "VALUES (?, ?, ?, ?, ?) ON CONFLICT (code) DO UPDATE SET "
            "session_id = excluded.session_id, flight_id = excluded.flight_id, "
            "seats = excluded.seats, expires = excluded.expires",
            (booking["code"], bookings.session_id, wanted, json.dumps(option["seats"]), expires),
        )
    return bookings.get(booking["code"])


def discard(bookings: Bookings, code: str) -> dict:
    booking = bookings.get(code)
    with bookings.conn:
        bookings.conn.execute(
            "DELETE FROM reschedule_proposals WHERE code = ? AND session_id = ?",
            (booking["code"], bookings.session_id),
        )
    return bookings.get(booking["code"])


def confirm(bookings: Bookings, code: str) -> dict:
    """Pindahkan booking. Hanya dipanggil dari tombol pengguna, bukan oleh agent."""
    booking = _eligible(bookings, code)
    pending = booking["pending_reschedule"]
    if not pending:
        raise BookingError("Usulan jadwal ulang tidak ada atau sudah kedaluwarsa")
    # Pastikan penerbangan masih menjadi pilihan sah (belum delay, belum terlalu dekat).
    if not any(o["flight_id"] == pending["flight_id"] for o in _options(bookings, booking)):
        raise BookingError("Pilihan itu sudah tidak tersedia. Pilih ulang.")
    conn, code = bookings.conn, booking["code"]
    mapping = dict(zip(booking["seats"], pending["seats"]))
    try:
        with conn:  # semua berpindah atau tidak sama sekali
            claimed = conn.execute(
                "DELETE FROM reschedule_proposals WHERE code = ? AND session_id = ? "
                "AND flight_id = ?",
                (code, bookings.session_id, pending["flight_id"]),
            )
            released = conn.execute("DELETE FROM taken_seats WHERE booking_code = ?", (code,))
            if claimed.rowcount != 1 or released.rowcount != len(mapping):
                raise BookingError("Booking baru saja berubah. Ulangi permintaan.")
            conn.executemany(
                "INSERT INTO taken_seats (flight_id, seat, booking_code) VALUES (?, ?, ?)",
                [(pending["flight_id"], s, code) for s in sorted(pending["seats"])],
            )
            _move_rows(conn, "passengers", ("name",), code, mapping)
            _move_rows(conn, "extras", ("baggage_kg", "meal"), code, mapping)
            conn.execute(
                "UPDATE bookings SET flight_id = ?, seats = ? WHERE code = ?",
                (pending["flight_id"], json.dumps(pending["seats"]), code),
            )
            # boarding pass dan usulan lain milik penerbangan lama tidak berlaku lagi
            for table in ("boarding_passes", "seat_changes", "extra_proposals"):
                conn.execute(f"DELETE FROM {table} WHERE code = ?", (code,))
    except CONFLICT_ERRORS as e:
        raise BookingError("Kursi baru saja diambil orang lain. Pilih ulang.") from e
    return bookings.get(code)


def _move_rows(conn, table: str, columns: tuple, code: str, mapping: dict) -> None:
    """Pindahkan baris per kursi. Hapus lalu sisipkan agar pertukaran nomor tidak bentrok.
    Nama tabel dan kolom berasal dari kode, bukan input."""
    key = "booking_code" if table == "passengers" else "code"
    listed = ", ".join(columns)
    rows = conn.execute(
        f"SELECT seat, {listed} FROM {table} WHERE {key} = ?", (code,)
    ).fetchall()
    conn.execute(f"DELETE FROM {table} WHERE {key} = ?", (code,))
    if rows:
        marks = ", ".join("?" * (len(columns) + 2))
        conn.executemany(
            f"INSERT INTO {table} ({key}, seat, {listed}) VALUES ({marks})",
            [(code, mapping[seat], *values) for seat, *values in rows],
        )
