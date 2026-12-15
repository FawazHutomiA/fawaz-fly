"""Akun, password, sesi login, peran, dan hak akses. Tidak bergantung pada FastAPI.

Penumpang mendaftar dengan email dan password, lalu memverifikasi email lewat link sebelum bisa
masuk. Petugas (staff dan admin) memakai username dan dibuat oleh admin, tanpa verifikasi email.
"""

import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone

from db import CONFLICT_ERRORS

ROLES = ("passenger", "staff", "admin")
PERMISSIONS = {
    "guest": {"browse"},
    "passenger": {"browse", "book"},
    "staff": {"browse", "view_ops", "handle_requests"},
    "admin": {"browse", "view_ops", "handle_requests", "manage"},
}
USERNAME = re.compile(r"[a-z0-9_-]{3,20}")
EMAIL = re.compile(r"[a-z0-9._%+-]{1,64}@[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}")
MAX_EMAIL = 254
VERIFY_HOURS = 24
MAX_VERIFY_MAILS_PER_HOUR = 3  # kirim ulang email verifikasi per akun
MIN_PASSWORD, MAX_PASSWORD = 8, 72
SESSION_DAYS = 7
# Batas gagal login per 15 menit. Tidak ada batas global: dulu 100 kegagalan dari siapa pun
# mengunci login semua pengguna. Mengunci satu akun kini butuh banyak alamat IP berbeda.
MAX_FAILURES_PER_USER_IP = 5  # satu username dari satu IP (tebak password terarah)
MAX_FAILURES_PER_IP = 30  # satu IP ke banyak username (password spraying)
MAX_FAILURES_PER_USER = 30  # satu username dari banyak IP (brute force terdistribusi)
FAILURE_WINDOW = timedelta(minutes=15)
MAX_REGISTRATIONS_PER_DAY = 100
SCRYPT = {"n": 2**14, "r": 8, "p": 1, "dklen": 32}


class AuthError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


def allowed(role: str, permission: str) -> bool:
    return permission in PERMISSIONS.get(role, set())


def role_of(user: dict | None) -> str:
    return user["role"] if user else "guest"


def owner_of(user: dict | None, session_id: str) -> str:
    """Pemilik data: akun jika login, selain itu sesi browser."""
    return f"user:{user['id']}" if user else session_id


def _stamp(moment: datetime) -> str:
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _now(now: datetime | None) -> datetime:
    return now or datetime.now(timezone.utc)


def hash_password(password: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.scrypt(password.encode(), salt=salt, **SCRYPT)
    return f"scrypt${salt.hex()}${digest.hex()}"


def password_matches(password: str, stored: str) -> bool:
    _, salt, digest = stored.split("$")
    actual = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), **SCRYPT)
    return hmac.compare_digest(actual, bytes.fromhex(digest))


# Dipakai saat username tidak ada agar waktu respons tidak membocorkan keberadaan akun.
_DUMMY_HASH = hash_password(secrets.token_hex(16))


def _check_password(password: str) -> None:
    if not MIN_PASSWORD <= len(password) <= MAX_PASSWORD:
        raise AuthError(400, f"Password {MIN_PASSWORD} sampai {MAX_PASSWORD} karakter")


def _count(conn, kind: str, since: datetime, key: str | None = None) -> int:
    sql = "SELECT COUNT(*) FROM auth_events WHERE kind = ? AND created > ?"
    params = [kind, _stamp(since)]
    if key is not None:
        sql += " AND key = ?"
        params.append(key)
    return conn.execute(sql, params).fetchone()[0]


def _record(conn, kind: str, key: str, now: datetime) -> None:
    with conn:
        conn.execute("INSERT INTO auth_events VALUES (?, ?, ?)", (kind, key, _stamp(now)))


def normalize_email(email: str) -> str:
    email = str(email).strip().lower()
    if len(email) > MAX_EMAIL or not EMAIL.fullmatch(email):
        raise AuthError(400, "Alamat email tidak valid")
    return email


def create_user(
    conn, username: str, password: str, role: str, now: datetime | None = None,
    *, verified: bool = True,
) -> dict:
    """Akun petugas (username) dari skrip admin dan dashboard. Penumpang lewat register()."""
    username = str(username).strip().lower()
    if not USERNAME.fullmatch(username) and not (role == "passenger" and EMAIL.fullmatch(username)):
        raise AuthError(400, "Username 3-20 karakter: huruf kecil, angka, - atau _")
    _check_password(password)
    if role not in ROLES:
        raise AuthError(400, "Peran tidak dikenal")
    user_id = secrets.token_hex(12)
    try:
        with conn:
            conn.execute(
                "INSERT INTO users (id, username, password, role, created, disabled, verified) "
                "VALUES (?, ?, ?, ?, ?, 0, ?)",
                (user_id, username, hash_password(password), role, _stamp(_now(now)), int(verified)),
            )
    except CONFLICT_ERRORS as e:
        raise AuthError(409, "Email sudah terdaftar" if "@" in username else "Username sudah dipakai") from e
    return {"id": user_id, "username": username, "role": role}


def register(conn, email: str, password: str, now: datetime | None = None) -> tuple[dict, str]:
    """Pendaftaran publik: selalu penumpang, belum terverifikasi. Kembalikan akun dan token
    verifikasi yang dikirim lewat email (database hanya menyimpan hash-nya)."""
    now = _now(now)
    email = normalize_email(email)
    if _count(conn, "register", now - timedelta(days=1)) >= MAX_REGISTRATIONS_PER_DAY:
        raise AuthError(429, "Pendaftaran hari ini sudah penuh. Coba lagi besok.")
    user = create_user(conn, email, password, "passenger", now, verified=False)
    _record(conn, "register", email, now)
    return user, _verification_token(conn, user["id"], now)


def _verification_token(conn, user_id: str, now: datetime) -> str:
    token = secrets.token_urlsafe(32)
    with conn:
        conn.execute("DELETE FROM email_tokens WHERE expires <= ?", (_stamp(now),))
        conn.execute(
            "INSERT INTO email_tokens (token, user_id, expires) VALUES (?, ?, ?)",
            (_token_hash(token), user_id, _stamp(now + timedelta(hours=VERIFY_HOURS))),
        )
    _record(conn, "verify_mail", user_id, now)
    return token


def verify_email(conn, token: str, now: datetime | None = None) -> dict:
    """Tandai email terverifikasi. Token sekali pakai dan berlaku VERIFY_HOURS jam."""
    now = _now(now)
    row = None
    if token and len(token) <= 100:
        row = conn.execute(
            "SELECT u.id, u.username, u.role FROM email_tokens t JOIN users u ON u.id = t.user_id "
            "WHERE t.token = ? AND t.expires > ? AND u.disabled = 0",
            (_token_hash(token), _stamp(now)),
        ).fetchone()
    if not row:
        raise AuthError(400, "Link verifikasi tidak berlaku atau sudah kedaluwarsa")
    with conn:
        conn.execute("UPDATE users SET verified = 1 WHERE id = ?", (row[0],))
        conn.execute("DELETE FROM email_tokens WHERE user_id = ?", (row[0],))
    return {"id": row[0], "username": row[1], "role": row[2]}


def resend_verification(
    conn, email: str, password: str, now: datetime | None = None, *, ip: str = "unknown"
) -> tuple[dict, str]:
    """Kirim ulang link verifikasi. Butuh password yang benar agar tidak bisa dipakai
    untuk membanjiri kotak masuk orang lain."""
    now = _now(now)
    user = _check_credentials(conn, email, password, now, ip)
    if user["verified"]:
        raise AuthError(400, "Email sudah terverifikasi. Silakan masuk.")
    if _count(conn, "verify_mail", now - timedelta(hours=1), user["id"]) >= MAX_VERIFY_MAILS_PER_HOUR:
        raise AuthError(429, "Terlalu sering. Coba kirim ulang dalam satu jam.")
    return user, _verification_token(conn, user["id"], now)


def _failure_keys(username: str, ip: str) -> dict[str, tuple[str, int]]:
    """Jenis event -> (kunci, batas). Satu kegagalan dicatat di ketiganya."""
    return {
        "failure_pair": (f"{username}|{ip}", MAX_FAILURES_PER_USER_IP),
        "failure_ip": (ip, MAX_FAILURES_PER_IP),
        "failure": (username, MAX_FAILURES_PER_USER),
    }


def _check_credentials(conn, username: str, password: str, now: datetime, ip: str) -> dict:
    """Cek username atau email dan password, dengan batas gagal login."""
    username = str(username).strip().lower()[:MAX_EMAIL]
    ip = str(ip)[:64] or "unknown"
    keys = _failure_keys(username, ip)
    window = now - FAILURE_WINDOW
    if any(_count(conn, kind, window, key) >= limit for kind, (key, limit) in keys.items()):
        raise AuthError(429, "Terlalu banyak percobaan. Coba lagi dalam 15 menit.")
    row = conn.execute(
        "SELECT id, password, role, disabled, verified FROM users WHERE username = ?", (username,)
    ).fetchone()
    valid = password_matches(str(password)[:MAX_PASSWORD], row[1] if row else _DUMMY_HASH)
    if not row or not valid or row[3] or len(str(password)) > MAX_PASSWORD:
        with conn:
            for kind, (key, _) in keys.items():
                conn.execute("INSERT INTO auth_events VALUES (?, ?, ?)", (kind, key, _stamp(now)))
        raise AuthError(401, "Email/username atau password salah")
    return {"id": row[0], "username": username, "role": row[2], "verified": bool(row[4])}


def authenticate(
    conn, username: str, password: str, now: datetime | None = None, *, ip: str = "unknown"
) -> dict:
    """ip berasal dari server (lihat client_ip di main.py), bukan dari isi permintaan."""
    user = _check_credentials(conn, username, password, _now(now), ip)
    if not user["verified"]:
        # Hanya terlihat oleh yang tahu password, jadi tidak membocorkan akun orang lain.
        raise AuthError(403, "Email belum diverifikasi. Buka link di email Anda atau kirim ulang.")
    return {"id": user["id"], "username": user["username"], "role": user["role"]}


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def start_session(conn, user_id: str, now: datetime | None = None) -> str:
    """Kembalikan token untuk cookie; database hanya menyimpan hash-nya."""
    now = _now(now)
    token = secrets.token_urlsafe(32)
    with conn:
        conn.execute("DELETE FROM auth_sessions WHERE expires <= ?", (_stamp(now),))
        conn.execute(
            "INSERT INTO auth_sessions (token, user_id, expires) VALUES (?, ?, ?)",
            (_token_hash(token), user_id, _stamp(now + timedelta(days=SESSION_DAYS))),
        )
    return token


def user_for(conn, token: str | None, now: datetime | None = None) -> dict | None:
    if not token or len(token) > 100:
        return None
    row = conn.execute(
        "SELECT u.id, u.username, u.role FROM auth_sessions s JOIN users u ON u.id = s.user_id "
        "WHERE s.token = ? AND s.expires > ? AND u.disabled = 0 AND u.verified = 1",
        (_token_hash(token), _stamp(_now(now))),
    ).fetchone()
    if not row:
        return None
    return {"id": row[0], "username": row[1], "role": row[2]}


def end_session(conn, token: str | None) -> None:
    if token:
        with conn:
            conn.execute("DELETE FROM auth_sessions WHERE token = ?", (_token_hash(token),))


def set_password(conn, username: str, password: str) -> bool:
    """Ganti password dan keluarkan semua sesi akun itu."""
    _check_password(password)
    username = username.strip().lower()
    with conn:
        changed = conn.execute(
            "UPDATE users SET password = ? WHERE username = ?", (hash_password(password), username)
        )
        conn.execute(
            "DELETE FROM auth_sessions WHERE user_id IN (SELECT id FROM users WHERE username = ?)",
            (username,),
        )
    return changed.rowcount == 1


def set_disabled(conn, username: str, disabled: bool) -> bool:
    username = username.strip().lower()
    with conn:
        changed = conn.execute(
            "UPDATE users SET disabled = ? WHERE username = ?", (int(disabled), username)
        )
        if disabled:
            conn.execute(
                "DELETE FROM auth_sessions WHERE user_id IN "
                "(SELECT id FROM users WHERE username = ?)",
                (username,),
            )
    return changed.rowcount == 1


def claim_guest_bookings(conn, guest_session: str, user: dict) -> None:
    """Booking yang dibuat browser ini sebelum ada akun dipindahkan ke akun penumpang."""
    if user["role"] != "passenger" or not guest_session:
        return
    owner = owner_of(user, guest_session)
    with conn:
        conn.execute("UPDATE bookings SET session_id = ? WHERE session_id = ?", (owner, guest_session))
        conn.execute(
            "UPDATE booking_access SET session_id = ? WHERE session_id = ? AND code NOT IN "
            "(SELECT code FROM booking_access WHERE session_id = ?)",
            (owner, guest_session, owner),
        )
