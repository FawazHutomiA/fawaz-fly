"""Alat admin di terminal (dashboard menyusul di Sprint 6).

python admin.py                 daftar pengajuan pembatalan
python admin.py setujui KODE    batalkan booking dan lepaskan kursinya
python admin.py tolak KODE

Database mengikuti FLY_DATABASE_URL (Neon) atau DB_PATH/fawazfly.db.
"""

import sys
from datetime import datetime, timezone

from aftersales import open_requests, resolve_cancellation
from db import connect, database_url


def main(arguments: list[str]) -> None:
    if arguments and (len(arguments) != 2 or arguments[0] not in ("setujui", "tolak")):
        sys.exit(__doc__)
    conn = connect(database_url())
    try:
        if not arguments:
            requests = open_requests(conn)
            print(f"Pengajuan pembatalan terbuka: {len(requests)}")
            for code, flight, seats, total, reason, created in requests:
                print(f"  {code}  {flight}  {seats}  Rp{total}  [{created}] {reason!r}")
        else:
            approve = arguments[0] == "setujui"
            done = resolve_cancellation(conn, arguments[1], approve, datetime.now(timezone.utc))
            print("Selesai." if done else "Tidak ada pengajuan terbuka untuk kode itu.")
    finally:
        conn.close()


if __name__ == "__main__":
    main(sys.argv[1:])
