"""Isi jadwal 14 hari ke database. Jalankan sekali sebelum deploy agar permintaan pertama cepat.

    $env:FLY_DATABASE_URL = "postgresql://..."    # dari Neon
    .\\.venv\\Scripts\\python seed.py

Aman dijalankan berulang.
"""

from db import connect, database_url
from schedule import ensure_schedule

if __name__ == "__main__":
    conn = connect(database_url())
    ensure_schedule(conn)
    flights = conn.execute("SELECT COUNT(*) FROM flights").fetchone()[0]
    print(f"Selesai. Jumlah penerbangan: {flights}")
    conn.close()
