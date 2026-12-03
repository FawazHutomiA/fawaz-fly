"""Tools yang boleh dipanggil agent. Semua data dan harga berasal dari server."""

from datetime import date, datetime

import aftersales
import auth
import checkin
import delays
import retrieval
import seats
from bookings import BookingError, Bookings
from schedule import AIRPORTS, local_now

PREFERENCES = ("any", "window", "aisle")
BOOKING_TOOLS = {  # butuh hak "book"; tool lain boleh dipakai tamu
    "hold_seats", "get_booking", "cancel_hold", "propose_seat_change",
    "request_cancellation", "propose_extras", "get_reschedule_options", "propose_reschedule",
}


def _airport(value: str) -> str | None:
    value = value.strip().lower()
    for code, (city, _) in AIRPORTS.items():
        if value in (code.lower(), city.lower()):
            return code
    return {"bali": "DPS", "jogja": "YIA", "yogya": "YIA"}.get(value)


def _for_model(booking: dict) -> dict:
    """Nama penumpang dan token boarding pass tidak pernah dikirim ke model."""
    return {k: v for k, v in booking.items() if k not in ("passengers", "boarding_passes")}


class FlightTools:
    def __init__(
        self, conn, now: datetime | None = None, session_id: str = "", embedder=None,
        role: str = "guest",
    ):
        """session_id = pemilik data (akun atau sesi). role berasal dari server, bukan dari chat."""
        self.role = role
        self.conn = conn
        self.embedder = embedder  # tanpa embedder, pencarian aturan memakai kata kunci
        self.now = now  # hanya diisi saat tes
        self.bookings = Bookings(conn, session_id, now)

    def _flight(self, flight_id: str) -> dict | None:
        row = self.conn.execute(
            "SELECT id, code, origin, destination, date, departs, arrives, base_fare "
            "FROM flights WHERE id = ?",
            (flight_id.strip().upper(),),
        ).fetchone()
        if not row:
            return None
        keys = ("flight_id", "code", "origin", "destination", "date", "departs", "arrives")
        return {**dict(zip(keys, row[:-1])), "base_fare": row[-1]}

    def _departed(self, flight: dict) -> bool:
        now = local_now(flight["origin"], self.now).strftime("%Y-%m-%d %H:%M")
        return f"{flight['date']} {flight['departs']}" <= now

    def _taken(self, flight_id: str) -> set[str]:
        self.bookings.release_expired()
        rows = self.conn.execute(
            "SELECT seat FROM taken_seats WHERE flight_id = ?", (flight_id,)
        )
        return {seat for (seat,) in rows}

    def _open_flight(self, flight_id: str) -> dict:
        flight = self._flight(flight_id)
        if not flight:
            return {"error": "Penerbangan tidak ditemukan. Cari dulu dengan search_flights."}
        if self._departed(flight):
            return {"error": "Penerbangan sudah berangkat"}
        return flight

    def search_flights(self, origin: str, destination: str, date_: str) -> dict:
        start, end = _airport(origin), _airport(destination)
        if not start or not end or start == end:
            cities = [f"{city} ({code})" for code, (city, _) in AIRPORTS.items()]
            return {"error": "Rute tidak valid", "airports": cities}
        try:
            day = date.fromisoformat(date_).isoformat()
        except ValueError:
            return {"error": "Tanggal harus berformat YYYY-MM-DD"}
        ids = self.conn.execute(
            "SELECT id FROM flights WHERE origin = ? AND destination = ? AND date = ?",
            (start, end, day),
        ).fetchall()
        found = []
        for (flight_id,) in ids:
            flight = self._flight(flight_id)
            if self._departed(flight):
                continue
            taken = self._taken(flight_id)
            available = {c: len(set(seats.all_seats(c)) - taken) for c in seats.CABINS}
            fare = flight.pop("base_fare")
            delay = delays.delay_of(self.conn, flight_id)
            found.append(
                {**flight, "price_from": fare, "available": available,
                 "delay_minutes": delay["minutes"] if delay else 0}
            )
        found.sort(key=lambda f: (f["price_from"], f["departs"]))
        return {"flights": found}

    def get_seat_map(self, flight_id: str) -> dict:
        """Ringkas untuk model: kursi kosong per baris. Peta visual diambil UI sendiri."""
        flight = self._open_flight(flight_id)
        if "error" in flight:
            return flight
        taken = self._taken(flight["flight_id"])
        free = {}
        for cabin in seats.CABINS:
            by_row = {}
            for seat in seats.all_seats(cabin):
                if seat not in taken:
                    by_row.setdefault(seat[:-1], []).append(seat[-1])
            free[cabin] = {row: "".join(letters) for row, letters in by_row.items()}
        return {
            "flight_id": flight["flight_id"],
            "free_seats_by_row": free,
            "exit_rows": list(seats.EXIT_ROWS),
        }

    def get_seat_info(self, flight_id: str, seat: str) -> dict:
        flight = self._open_flight(flight_id)
        if "error" in flight:
            return flight
        info = seats.seat_info(seat, flight["base_fare"])
        if not info:
            return {"error": "Kursi tidak ada di pesawat ini"}
        return {**info, "available": info["seat"] not in self._taken(flight["flight_id"])}

    def recommend_seats(self, flight_id: str, count: int, cabin: str, preference: str) -> dict:
        flight = self._open_flight(flight_id)
        if "error" in flight:
            return flight
        if not isinstance(count, (int, float)) or count != int(count) or not 1 <= count <= 4:
            return {"error": "Jumlah penumpang 1 sampai 4"}
        if cabin not in seats.CABINS or preference not in PREFERENCES:
            return {"error": "Kabin atau preferensi tidak valid"}
        options = seats.recommend(
            self._taken(flight["flight_id"]), flight["base_fare"], int(count), cabin, preference
        )
        return {"flight_id": flight["flight_id"], "options": options}

    def hold_seats(self, flight_id: str, seat_numbers: list) -> dict:
        if isinstance(seat_numbers, list) and any(
            isinstance(s, str) and s.strip()[:-1] in map(str, seats.EXIT_ROWS)
            for s in seat_numbers
        ):
            return {
                "error": "Kursi pintu darurat punya syarat. "
                "Minta pengguna memilihnya sendiri lewat peta kursi.",
                "flight_id": flight_id,
            }
        try:
            booking = self.bookings.hold(flight_id, seat_numbers)
        except BookingError as e:
            return {"error": str(e)}
        return {"booking": _for_model(booking)}

    def get_booking(self) -> dict:
        """Booking milik sesi ini saja. Nama penumpang tidak dikirim ke model."""
        return {"bookings": [_for_model(b) for b in self.bookings.mine()]}

    def cancel_hold(self) -> dict:
        return self.bookings.cancel_hold()

    def search_policy(self, query: str) -> dict:
        query = query.strip()[:300]
        if not query:
            return {"error": "Pertanyaan kosong"}
        return retrieval.search(self.conn, query, self.embedder)

    def get_flight_status(self, flight_id: str) -> dict:
        flight = self._flight(flight_id)
        if not flight:
            return {"error": "Penerbangan tidak ditemukan. Cari dulu dengan search_flights."}
        delay = delays.delay_of(self.conn, flight["flight_id"])
        return {
            "flight_id": flight["flight_id"],
            "scheduled": f"{flight['date']} {flight['departs']}",
            "status": "terlambat" if delay else "sesuai jadwal",
            "delay": delay,
        }

    def get_reschedule_options(self, code: str) -> dict:
        try:
            return delays.options(self.bookings, code)
        except BookingError as e:
            return {"error": str(e)}

    def propose_reschedule(self, code: str, new_flight_id: str) -> dict:
        return self._manage(lambda: delays.propose(self.bookings, code, new_flight_id))

    def _manage(self, action) -> dict:
        try:
            booking = action()
        except BookingError as e:
            return {"error": str(e)}
        return {"booking": _for_model(booking)}

    def propose_extras(
        self, code: str, seat: str, baggage_kg: int, meal: str
    ) -> dict:
        return self._manage(
            lambda: checkin.propose_extras(self.bookings, code, seat, baggage_kg, meal)
        )

    def propose_seat_change(self, code: str, old_seat: str, new_seat: str) -> dict:
        return self._manage(
            lambda: aftersales.propose_seat_change(self.bookings, code, old_seat, new_seat)
        )

    def request_cancellation(self, code: str, reason: str) -> dict:
        return self._manage(lambda: aftersales.request_cancellation(self.bookings, code, reason))

    def seat_map_view(self, flight_id: str) -> dict:
        """Data lengkap untuk peta kursi di UI (bukan tool model)."""
        flight = self._open_flight(flight_id)
        if "error" in flight:
            return flight
        taken = self._taken(flight["flight_id"])
        fare = flight.pop("base_fare")
        every = seats.all_seats("business") + seats.all_seats("economy")
        rows = self.conn.execute(
            "SELECT t.seat FROM taken_seats t JOIN bookings b ON b.code = t.booking_code "
            "WHERE t.flight_id = ? AND b.session_id = ? AND b.status = 'held'",
            (flight["flight_id"], self.bookings.session_id),
        )
        mine = {seat for (seat,) in rows}  # kursi yang sedang ditahan sesi ini
        return {
            "flight": flight,
            "seats": [
                {
                    **seats.seat_info(s, fare),
                    "available": s not in taken or s in mine,
                    "mine": s in mine,
                }
                for s in every
            ],
        }

    def run(self, name: str, arguments: dict) -> dict:
        """Satu-satunya pintu pemanggilan tool dari agent."""
        tools = {
            "search_flights": self.search_flights,
            "get_seat_map": self.get_seat_map,
            "get_seat_info": self.get_seat_info,
            "recommend_seats": self.recommend_seats,
            "hold_seats": self.hold_seats,
            "get_booking": self.get_booking,
            "cancel_hold": self.cancel_hold,
            "propose_seat_change": self.propose_seat_change,
            "request_cancellation": self.request_cancellation,
            "search_policy": self.search_policy,
            "propose_extras": self.propose_extras,
            "get_flight_status": self.get_flight_status,
            "get_reschedule_options": self.get_reschedule_options,
            "propose_reschedule": self.propose_reschedule,
        }
        if name not in tools:
            return {"error": f"Tool tidak dikenal: {name}"}
        if name in BOOKING_TOOLS and not auth.allowed(self.role, "book"):
            if self.role == "guest":
                return {"error": "Pengguna belum login", "login_required": True}
            return {"error": "Akun petugas tidak bisa memesan. Gunakan akun penumpang."}
        arguments = dict(arguments or {})
        if name == "search_flights" and "date" in arguments:
            arguments["date_"] = arguments.pop("date")
        try:
            return tools[name](**arguments)
        except (TypeError, AttributeError, ValueError) as e:
            return {"error": f"Argumen tidak valid: {e}"}


def _tool(name: str, description: str, properties: dict) -> dict:
    return {
        "type": "function",
        "name": name,
        "description": description,
        "parameters": {"type": "object", "properties": properties, "required": list(properties)},
    }


def _text(description: str) -> dict:
    return {"type": "string", "description": description}


_FLIGHT = _text("flight_id dari search_flights, misalnya FF101-20261202")

TOOL_DECLARATIONS = [
    _tool(
        "search_flights",
        "Cari penerbangan untuk satu rute dan tanggal, termurah dulu.",
        {
            "origin": _text("Kota atau kode bandara asal"),
            "destination": _text("Kota atau kode bandara tujuan"),
            "date": _text("Tanggal berangkat YYYY-MM-DD"),
        },
    ),
    _tool("get_seat_map", "Daftar kursi kosong per baris.", {"flight_id": _FLIGHT}),
    _tool(
        "get_seat_info",
        "Keterangan satu kursi: kabin, posisi, ruang kaki, harga, ketersediaan.",
        {"flight_id": _FLIGHT, "seat": _text("Nomor kursi, misalnya 14A")},
    ),
    _tool(
        "recommend_seats",
        "Sarankan kursi bersebelahan untuk 1 sampai 4 penumpang.",
        {
            "flight_id": _FLIGHT,
            "count": {"type": "integer", "description": "Jumlah penumpang, 1 sampai 4"},
            "cabin": {"type": "string", "enum": list(seats.CABINS)},
            "preference": {"type": "string", "enum": list(PREFERENCES)},
        },
    ),
    _tool(
        "hold_seats",
        "Tahan kursi 10 menit. Panggil hanya setelah pengguna setuju dengan kursi tertentu. "
        "Ini belum pembayaran. Tahanan sebelumnya akan diganti.",
        {
            "flight_id": _FLIGHT,
            "seat_numbers": {
                "type": "array",
                "items": {"type": "string"},
                "description": "1 sampai 4 nomor kursi, misalnya ['14A', '14B']",
            },
        },
    ),
    _tool("get_booking", "Status booking dan tahanan kursi milik pengguna ini.", {}),
    _tool("cancel_hold", "Lepaskan kursi yang sedang ditahan, atas permintaan pengguna.", {}),
    _tool(
        "propose_seat_change",
        "Usulkan ganti kursi pada booking lunas. Belum mengubah apa pun: pengguna harus "
        "menekan tombol konfirmasi di panel booking.",
        {
            "code": _text("Kode booking dari get_booking"),
            "old_seat": _text("Kursi sekarang, misalnya 14A"),
            "new_seat": _text("Kursi yang diinginkan"),
        },
    ),
    _tool(
        "request_cancellation",
        "Ajukan pembatalan booking lunas ke admin. Panggil hanya setelah pengguna "
        "menegaskan ingin membatalkan dan memberi alasan.",
        {"code": _text("Kode booking dari get_booking"), "reason": _text("Alasan dari pengguna")},
    ),
    _tool(
        "propose_extras",
        "Usulkan bagasi tambahan dan/atau makanan untuk satu penumpang pada booking lunas. "
        "Belum membeli: pengguna harus menekan tombol bayar di panel booking.",
        {
            "code": _text("Kode booking dari get_booking"),
            "seat": _text("Kursi penumpang, misalnya 14A"),
            "baggage_kg": {"type": "integer", "description": "0, 5, 10, 15, atau 20"},
            "meal": {"type": "string", "enum": ["none", *checkin.MEALS]},
        },
    ),
    _tool(
        "get_flight_status",
        "Status penerbangan: sesuai jadwal atau terlambat.",
        {"flight_id": _FLIGHT},
    ),
    _tool(
        "get_reschedule_options",
        "Penerbangan pengganti gratis untuk booking yang penerbangannya delay minimal 60 menit.",
        {"code": _text("Kode booking dari get_booking")},
    ),
    _tool(
        "propose_reschedule",
        "Usulkan pindah ke penerbangan pengganti yang dipilih pengguna. Belum memindahkan: "
        "pengguna harus menekan tombol konfirmasi di panel booking.",
        {
            "code": _text("Kode booking dari get_booking"),
            "new_flight_id": _text("flight_id dari get_reschedule_options"),
        },
    ),
    _tool(
        "search_policy",
        "Cari aturan resmi Fawaz Fly: bagasi, barang terlarang, pembatalan, refund, ganti kursi "
        "atau jadwal, check-in, dokumen, pintu darurat.",
        {"query": _text("Pertanyaan pengguna dalam bahasa Indonesia")},
    ),
]
