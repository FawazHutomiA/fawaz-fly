"""Tools yang boleh dipanggil agent. Semua data dan harga berasal dari server."""

from datetime import date, datetime

import seats
from schedule import AIRPORTS, local_now

PREFERENCES = ("any", "window", "aisle")


def _airport(value: str) -> str | None:
    value = value.strip().lower()
    for code, (city, _) in AIRPORTS.items():
        if value in (code.lower(), city.lower()):
            return code
    return {"bali": "DPS", "jogja": "YIA", "yogya": "YIA"}.get(value)


class FlightTools:
    def __init__(self, conn, now: datetime | None = None):
        self.conn = conn
        self.now = now  # hanya diisi saat tes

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
            found.append({**flight, "price_from": fare, "available": available})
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

    def seat_map_view(self, flight_id: str) -> dict:
        """Data lengkap untuk peta kursi di UI (bukan tool model)."""
        flight = self._open_flight(flight_id)
        if "error" in flight:
            return flight
        taken = self._taken(flight["flight_id"])
        fare = flight.pop("base_fare")
        every = seats.all_seats("business") + seats.all_seats("economy")
        return {
            "flight": flight,
            "seats": [{**seats.seat_info(s, fare), "available": s not in taken} for s in every],
        }

    def run(self, name: str, arguments: dict) -> dict:
        """Satu-satunya pintu pemanggilan tool dari agent."""
        tools = {
            "search_flights": self.search_flights,
            "get_seat_map": self.get_seat_map,
            "get_seat_info": self.get_seat_info,
            "recommend_seats": self.recommend_seats,
        }
        if name not in tools:
            return {"error": f"Tool tidak dikenal: {name}"}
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
]
