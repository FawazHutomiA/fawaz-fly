"""Jadwal simulasi 14 hari ke depan. Aman dijalankan berulang."""

import random
from datetime import date, datetime, timedelta, timezone

import seats

DAYS_AHEAD = 14
# kode: (kota, selisih jam dari UTC)
AIRPORTS = {
    "CGK": ("Jakarta", 7),
    "DPS": ("Denpasar", 8),
    "SUB": ("Surabaya", 7),
    "KNO": ("Medan", 7),
    "YIA": ("Yogyakarta", 7),
}
# (nomor, asal, tujuan, jam berangkat, durasi menit, tarif dasar)
ROUTES = [
    ("FF101", "CGK", "DPS", "07:00", 110, 850_000),
    ("FF105", "CGK", "DPS", "15:00", 110, 720_000),
    ("FF102", "DPS", "CGK", "10:00", 115, 830_000),
    ("FF106", "DPS", "CGK", "18:30", 115, 760_000),
    ("FF201", "CGK", "SUB", "06:30", 90, 620_000),
    ("FF202", "SUB", "CGK", "17:00", 90, 640_000),
    ("FF301", "CGK", "KNO", "08:15", 140, 980_000),
    ("FF302", "KNO", "CGK", "13:20", 140, 960_000),
    ("FF401", "CGK", "YIA", "09:45", 75, 520_000),
    ("FF402", "YIA", "CGK", "16:10", 75, 540_000),
]


def local_now(airport: str, now: datetime | None = None) -> datetime:
    now = now or datetime.now(timezone.utc)
    return now.astimezone(timezone(timedelta(hours=AIRPORTS[airport][1])))


def _arrival(departs: str, minutes: int, origin: str, destination: str) -> str:
    shift = AIRPORTS[destination][1] - AIRPORTS[origin][1]
    time = datetime.strptime(departs, "%H:%M") + timedelta(minutes=minutes, hours=shift)
    return time.strftime("%H:%M")


def ensure_schedule(conn, today: date | None = None) -> None:
    """Tambahkan penerbangan yang belum ada, dengan sebagian kursi sudah terisi (simulasi)."""
    today = today or local_now("CGK").date()
    last = (today + timedelta(days=DAYS_AHEAD)).isoformat()
    if conn.execute("SELECT 1 FROM flights WHERE date = ? LIMIT 1", (last,)).fetchone():
        return  # sudah lengkap; hindari menulis di setiap permintaan
    with conn:
        for offset in range(DAYS_AHEAD + 1):
            day = (today + timedelta(days=offset)).isoformat()
            for code, origin, destination, departs, minutes, fare in ROUTES:
                flight_id = f"{code}-{day.replace('-', '')}"
                inserted = conn.execute(
                    "INSERT INTO flights VALUES (?, ?, ?, ?, ?, ?, ?, ?) "
                    "ON CONFLICT (id) DO NOTHING",
                    (flight_id, code, origin, destination, day, departs,
                     _arrival(departs, minutes, origin, destination), fare),
                ).rowcount
                if inserted != 1:
                    continue
                rng = random.Random(flight_id)  # hasil sama untuk penerbangan yang sama
                every = seats.all_seats("business") + seats.all_seats("economy")
                taken = rng.sample(every, rng.randint(40, 120))
                conn.executemany(
                    "INSERT INTO taken_seats (flight_id, seat) VALUES (?, ?)",
                    [(flight_id, s) for s in taken],
                )
