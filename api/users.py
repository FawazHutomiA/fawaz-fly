"""Kelola akun dari terminal. Password diketik di terminal dan tidak ditampilkan.

python users.py daftar
python users.py buat USERNAME admin        peran: admin, staff, atau passenger
python users.py sandi USERNAME             ganti password
python users.py nonaktifkan USERNAME
python users.py aktifkan USERNAME

Database mengikuti DATABASE_URL (dari api/.env atau terminal), atau DB_PATH/fawazfly.db.
"""

import sys
from pathlib import Path
from getpass import getpass

from dotenv import load_dotenv

# Baca api/.env (mis. DATABASE_URL produksi). Variabel yang sudah diset di terminal tetap menang.
load_dotenv(Path(__file__).with_name(".env"))

import auth
from db import connect, database_url
from ops import record


def ask_password() -> str:
    first = getpass("Password baru: ")
    if getpass("Ulangi password: ") != first:
        sys.exit("Password tidak sama.")
    return first


def main(arguments: list[str]) -> None:
    command = arguments[0] if arguments else ""
    expected = {"daftar": 1, "buat": 3, "sandi": 2, "nonaktifkan": 2, "aktifkan": 2}
    if len(arguments) != expected.get(command):
        sys.exit(__doc__)
    conn = connect(database_url())
    try:
        if command == "daftar":
            rows = conn.execute(
                "SELECT username, role, disabled FROM users ORDER BY role, username"
            ).fetchall()
            for username, role, disabled in rows:
                print(f"  {username:<20} {role:<10} {'nonaktif' if disabled else ''}")
            print(f"Total: {len(rows)}")
        elif command == "buat":
            user = auth.create_user(conn, arguments[1], ask_password(), arguments[2])
            record(conn, "terminal", "buat akun", user["username"], user["role"])
            print(f"Akun {user['username']} ({user['role']}) dibuat.")
        elif command == "sandi":
            found = auth.set_password(conn, arguments[1], ask_password())
            if found:
                record(conn, "terminal", "ganti password", arguments[1])
            print("Password diganti." if found else "Akun tidak ditemukan.")
        else:
            found = auth.set_disabled(conn, arguments[1], command == "nonaktifkan")
            if found:
                record(conn, "terminal", f"{command} akun", arguments[1])
            print("Selesai." if found else "Akun tidak ditemukan.")
    except auth.AuthError as e:
        sys.exit(e.message)
    finally:
        conn.close()


if __name__ == "__main__":
    main(sys.argv[1:])
