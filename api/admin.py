"""Alat admin di terminal (dashboard web ada di /admin).

python admin.py                 daftar pengajuan pembatalan
python admin.py setujui KODE    batalkan booking dan lepaskan kursinya
python admin.py tolak KODE
python admin.py verifikasi "FAWAZFLY|KODE|KURSI|TOKEN"     isi teks hasil pindai QR

Database mengikuti DATABASE_URL (dari api/.env atau terminal), atau DB_PATH/fawazfly.db.
"""

import sys
from pathlib import Path

from dotenv import load_dotenv

# Baca api/.env (mis. DATABASE_URL produksi). Variabel yang sudah diset di terminal tetap menang.
load_dotenv(Path(__file__).with_name(".env"))

from aftersales import open_requests
from checkin import verify_pass
from db import connect, database_url
from ops import OpsError, decide_cancellation


def main(arguments: list[str]) -> None:
    if arguments and (len(arguments) != 2 or arguments[0] not in ("setujui", "tolak", "verifikasi")):
        sys.exit(__doc__)
    conn = connect(database_url())
    try:
        if arguments and arguments[0] == "verifikasi":
            result = verify_pass(conn, arguments[1])
            if result["valid"]:
                print(f"SAH: {result['name']}, kursi {result['seat']}, {result['flight_id']}")
            else:
                print(f"TIDAK SAH: {result['reason']}")
        elif not arguments:
            requests = open_requests(conn)
            print(f"Pengajuan pembatalan terbuka: {len(requests)}")
            for code, flight, seats, total, reason, created in requests:
                print(f"  {code}  {flight}  {seats}  Rp{total}  [{created}] {reason!r}")
        else:
            approve = arguments[0] == "setujui"
            try:
                decide_cancellation(conn, "terminal", arguments[1], approve)
                print("Selesai.")
            except OpsError as e:
                print(e.message)
    finally:
        conn.close()


if __name__ == "__main__":
    main(sys.argv[1:])
