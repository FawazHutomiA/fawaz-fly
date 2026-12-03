"""Tahan kursi, pembayaran simulasi, dan kode booking.

Anti double booking dijamin database: taken_seats punya PRIMARY KEY (flight_id, seat),
dan seluruh kursi dalam satu permintaan disimpan dalam satu transaksi.
"""

import json
import re
import secrets
from datetime import datetime, timedelta, timezone

import seats
from db import CONFLICT_ERRORS
from schedule import local_now

HOLD_MINUTES = 10
MAX_SEATS = 4
MAX_ACTIVE_HOLDS = 50  # semua pengunjung, agar kursi demo tidak diborong
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # tanpa 0/O dan 1/I
NAME_PATTERN = re.compile(r"[^\W\d_](?:[^\W\d_]|[ .'-]){1,39}")
CHECKIN_OPENS = timedelta(hours=24)  # sebelum berangkat
CHECKIN_CLOSES = timedelta(hours=1)


class BookingError(Exception):
    pass


def _stamp(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


ACCESSIBLE = (  # milik sesi ini, atau dibuka dengan kode dan nama belakang
    "(b.session_id = ? OR EXISTS "
    "(SELECT 1 FROM booking_access a WHERE a.code = b.code AND a.session_id = ?))"
)


class Bookings:
    """Booking dilihat dari satu sesi; sesi lain tidak bisa membaca atau mengubahnya
    kecuali membuktikan kode booking dan nama belakang penumpang (lihat aftersales.py)."""

    def __init__(self, conn, session_id: str, now: datetime | None = None):
        self.conn = conn
        self.session_id = session_id
        self._fixed_now = now  # hanya diisi saat tes

    def _now(self) -> datetime:
        return self._fixed_now or datetime.now(timezone.utc)

    def release_expired(self) -> None:
        now = _stamp(self._now())
        expired = "SELECT code FROM bookings WHERE status = 'held' AND hold_expires <= ?"
        if not self.conn.execute(expired + " LIMIT 1", (now,)).fetchone():
            return
        with self.conn:
            self.conn.execute(f"DELETE FROM taken_seats WHERE booking_code IN ({expired})", (now,))
            self.conn.execute(
                "UPDATE bookings SET status = 'expired' "
                "WHERE status = 'held' AND hold_expires <= ?",
                (now,),
            )

    def _flight(self, flight_id: str) -> tuple[str, int]:
        """(flight_id, tarif dasar) untuk penerbangan yang belum berangkat."""
        row = self.conn.execute(
            "SELECT id, origin, date, departs, base_fare FROM flights WHERE id = ?",
            (flight_id.strip().upper(),),
        ).fetchone()
        if not row:
            raise BookingError("Penerbangan tidak ditemukan")
        found, origin, date, departs, fare = row
        if f"{date} {departs}" <= local_now(origin, self._now()).strftime("%Y-%m-%d %H:%M"):
            raise BookingError("Penerbangan sudah berangkat")
        return found, fare

    def _release_own_hold(self) -> None:
        """Dipanggil di dalam transaksi."""
        self.conn.execute(
            "DELETE FROM taken_seats WHERE booking_code IN "
            "(SELECT code FROM bookings WHERE session_id = ? AND status = 'held')",
            (self.session_id,),
        )
        self.conn.execute(
            "UPDATE bookings SET status = 'cancelled' WHERE session_id = ? AND status = 'held'",
            (self.session_id,),
        )

    def hold(self, flight_id: str, wanted: list[str]) -> dict:
        """Tahan 1-4 kursi. Tahanan lama sesi ini diganti, hanya jika yang baru berhasil."""
        self.release_expired()
        flight_id, fare = self._flight(flight_id)
        if not isinstance(wanted, list) or not 1 <= len(wanted) <= MAX_SEATS:
            raise BookingError(f"Pilih 1 sampai {MAX_SEATS} kursi")
        infos = [seats.seat_info(s, fare) if isinstance(s, str) else None for s in wanted]
        if not all(infos):
            raise BookingError("Ada nomor kursi yang tidak valid")
        names = [i["seat"] for i in infos]
        if len(set(names)) != len(names):
            raise BookingError("Kursi yang sama dipilih dua kali")
        total = sum(i["price"] for i in infos)
        now = self._now()
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(6))
        try:
            with self.conn:  # gagal di satu kursi = semua dibatalkan, tahanan lama tetap ada
                self._release_own_hold()
                active = self.conn.execute(
                    "SELECT COUNT(*) FROM bookings WHERE status = 'held'"
                ).fetchone()[0]
                if active >= MAX_ACTIVE_HOLDS:
                    raise BookingError("Terlalu banyak kursi sedang ditahan. Coba lagi nanti.")
                self.conn.execute(
                    "INSERT INTO bookings (code, session_id, flight_id, seats, status, total, "
                    "hold_expires, created) VALUES (?, ?, ?, ?, 'held', ?, ?, ?)",
                    (code, self.session_id, flight_id, json.dumps(names), total,
                     _stamp(now + timedelta(minutes=HOLD_MINUTES)), _stamp(now)),
                )
                self.conn.executemany(  # urutan tetap agar PostgreSQL tidak deadlock
                    "INSERT INTO taken_seats (flight_id, seat, booking_code) VALUES (?, ?, ?)",
                    [(flight_id, seat, code) for seat in sorted(names)],
                )
        except CONFLICT_ERRORS as e:
            raise BookingError("Kursi baru saja diambil orang lain. Pilih kursi lain.") from e
        return self.get(code)

    def pay(self, code: str, names: dict, accept_exit_row: bool = False) -> dict:
        """Pembayaran simulasi. Hanya dipanggil dari tombol pengguna, bukan oleh agent."""
        self.release_expired()
        booking = self.get(code)
        if booking["status"] != "held":
            raise BookingError("Booking ini tidak sedang menunggu pembayaran")
        self._flight(booking["flight_id"])
        clean = {}
        for seat in booking["seats"]:
            name = " ".join(str(names.get(seat, "")).split())
            if not NAME_PATTERN.fullmatch(name):
                raise BookingError(f"Isi nama penumpang kursi {seat} (2-40 huruf)")
            clean[seat] = name
        if booking["exit_row_seats"] and accept_exit_row is not True:
            raise BookingError("Setujui syarat kursi pintu darurat")
        now = _stamp(self._now())
        with self.conn:
            paid = self.conn.execute(
                "UPDATE bookings SET status = 'paid', paid_at = ? WHERE code = ? "
                "AND session_id = ? AND status = 'held' AND hold_expires > ?",
                (now, booking["code"], self.session_id, now),
            )
            if paid.rowcount != 1:
                raise BookingError("Waktu tahan kursi sudah habis")
            self.conn.executemany(
                "INSERT INTO passengers (booking_code, seat, name) VALUES (?, ?, ?)",
                [(booking["code"], seat, name) for seat, name in clean.items()],
            )
        return self.get(booking["code"])

    def cancel_hold(self) -> dict:
        self.release_expired()
        with self.conn:
            self._release_own_hold()
        return {"status": "tahanan kursi dilepas"}

    def get(self, code: str) -> dict:
        row = self.conn.execute(
            "SELECT b.code, b.flight_id, b.seats, b.status, b.total, b.hold_expires, "
            "f.code, f.origin, f.destination, f.date, f.departs, f.arrives "
            "FROM bookings b JOIN flights f ON f.id = b.flight_id "
            "WHERE b.code = ? AND " + ACCESSIBLE,
            (str(code).strip().upper(), self.session_id, self.session_id),
        ).fetchone()
        if not row:
            raise BookingError("Booking tidak ditemukan")
        keys = ("code", "flight_id", "seats", "status", "total", "hold_expires",
                "flight_code", "origin", "destination", "date", "departs", "arrives")
        booking = dict(zip(keys, row))
        booking["seats"] = json.loads(booking["seats"])
        booking["exit_row_seats"] = [
            s for s in booking["seats"] if int(s[:-1]) in seats.EXIT_ROWS
        ]
        passengers = self.conn.execute(
            "SELECT seat, name FROM passengers WHERE booking_code = ?", (booking["code"],)
        )
        booking["passengers"] = dict(passengers.fetchall())
        change = self.conn.execute(
            "SELECT old_seat, new_seat, extra FROM seat_changes "
            "WHERE code = ? AND session_id = ? AND expires > ?",
            (booking["code"], self.session_id, _stamp(self._now())),
        ).fetchone()
        booking["pending_change"] = (
            {
                "old_seat": change[0],
                "new_seat": change[1],
                "extra": change[2],
                "exit_row": int(change[1][:-1]) in seats.EXIT_ROWS,
            }
            if change
            else None
        )
        request = self.conn.execute(
            "SELECT status, reason FROM cancel_requests WHERE code = ?", (booking["code"],)
        ).fetchone()
        booking["cancel_request"] = (
            {"status": request[0], "reason": request[1]} if request else None
        )
        self._add_checkin_and_extras(booking)
        self._add_disruption(booking)
        return booking

    def _add_disruption(self, booking: dict) -> None:
        from delays import delay_of  # impor di sini: delays mengimpor modul ini

        booking["delay"] = delay_of(self.conn, booking["flight_id"])
        row = self.conn.execute(
            "SELECT p.flight_id, p.seats, f.date, f.departs FROM reschedule_proposals p "
            "JOIN flights f ON f.id = p.flight_id "
            "WHERE p.code = ? AND p.session_id = ? AND p.expires > ?",
            (booking["code"], self.session_id, _stamp(self._now())),
        ).fetchone()
        booking["pending_reschedule"] = (
            {"flight_id": row[0], "seats": json.loads(row[1]), "date": row[2], "departs": row[3]}
            if row
            else None
        )

    def departure(self, booking: dict) -> tuple[datetime, datetime]:
        """(waktu berangkat, sekarang) dalam waktu setempat bandara asal, tanpa zona."""
        departs = datetime.strptime(f"{booking['date']} {booking['departs']}", "%Y-%m-%d %H:%M")
        return departs, local_now(booking["origin"], self._now()).replace(tzinfo=None)

    def _add_checkin_and_extras(self, booking: dict) -> None:
        code = booking["code"]
        passes = self.conn.execute(
            "SELECT b.seat, p.name, b.token FROM boarding_passes b JOIN passengers p "
            "ON p.booking_code = b.code AND p.seat = b.seat WHERE b.code = ? ORDER BY b.seat",
            (code,),
        ).fetchall()
        departs, now = self.departure(booking)
        opens, closes = departs - CHECKIN_OPENS, departs - CHECKIN_CLOSES
        booking["checked_in"] = bool(passes)
        booking["boarding_passes"] = (
            [{"seat": s, "name": n, "token": t} for s, n, t in passes]
            if booking["status"] == "paid"
            else []
        )
        booking["checkin"] = {
            "open": opens <= now <= closes,
            "opens_at": f"{opens:%Y-%m-%d %H:%M}",
            "closes_at": f"{closes:%Y-%m-%d %H:%M}",
        }
        rows = self.conn.execute("SELECT seat, baggage_kg, meal FROM extras WHERE code = ?", (code,))
        booking["extras"] = {s: {"baggage_kg": kg, "meal": meal} for s, kg, meal in rows}
        row = self.conn.execute(
            "SELECT seat, baggage_kg, meal, price FROM extra_proposals "
            "WHERE code = ? AND session_id = ? AND expires > ?",
            (code, self.session_id, _stamp(self._now())),
        ).fetchone()
        booking["pending_extras"] = (
            dict(zip(("seat", "baggage_kg", "meal", "price"), row)) if row else None
        )

    def mine(self) -> list[dict]:
        """Tahanan, booking lunas, dan booking yang dibatalkan admin, terbaru dulu."""
        self.release_expired()
        codes = self.conn.execute(
            "SELECT b.code FROM bookings b WHERE " + ACCESSIBLE + " AND "
            "(b.status IN ('held', 'paid') OR (b.status = 'cancelled' AND EXISTS "
            "(SELECT 1 FROM cancel_requests c WHERE c.code = b.code))) "
            "ORDER BY b.created DESC, b.code LIMIT 5",
            (self.session_id, self.session_id),
        ).fetchall()
        return [self.get(code) for (code,) in codes]
