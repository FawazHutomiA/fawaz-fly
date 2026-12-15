"""API Fawaz Fly.

Jalankan: python -m uvicorn main:app --reload --env-file .env --port 8000
"""

import os
import threading
import time
from contextlib import asynccontextmanager

from fastapi import Cookie, Depends, FastAPI, HTTPException, Request, Response
from fastapi.exception_handlers import http_exception_handler, request_validation_exception_handler
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from starlette.exceptions import HTTPException as StarletteHTTPException

import aftersales
import auth
import chat
import checkin
import delays
import logs
import mailer
import ops
from agent import create_client
from bookings import BookingError, Bookings
from db import connect, database_url
from schedule import ensure_schedule
from tools import FlightTools

lock = threading.Lock()  # satu pesan chat diproses pada satu waktu
logs.setup()
log = logs.log


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")):
        raise RuntimeError("GEMINI_API_KEY belum diisi")
    if os.getenv("VERCEL") and not database_url().startswith("postgres"):
        raise RuntimeError("Di Vercel, DATABASE_URL (PostgreSQL) wajib diisi")
    app.state.client = create_client()
    db = database_url()
    log.info("API siap. Database: %s", "PostgreSQL" if db.startswith("postgres") else f"SQLite {db}")
    yield


app = FastAPI(title="Fawaz Fly API", lifespan=lifespan)


def database():
    """Satu koneksi per permintaan."""
    conn = connect(database_url())
    try:
        ensure_schedule(conn)
    except Exception:
        conn.close()
        raise
    return conn


CLIENT_HEADER = ("x-fawazfly", "1")


@app.middleware("http")
async def require_client_header(request: Request, call_next):
    """Perlindungan CSRF: situs lain tidak bisa menambah header ini tanpa izin CORS."""
    name, value = CLIENT_HEADER
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get(name) != value:
        log.warning("Ditolak: header %s tidak ada (perlindungan CSRF)", name)
        return JSONResponse({"detail": "Permintaan ditolak"}, status_code=403)
    return await call_next(request)


@app.middleware("http")
async def log_requests(request: Request, call_next):
    """Satu baris log per permintaan + ID untuk menelusuri error. Dipasang terakhir = paling luar."""
    rid = logs.new_request_id(request.headers.get("x-vercel-id") or request.headers.get("x-request-id"))
    method, path = request.method, request.url.path
    started = time.perf_counter()
    log.debug("→ %s %s", method, path)
    try:
        response = await call_next(request)
    except Exception:
        ms = (time.perf_counter() - started) * 1000
        log.exception("✗ %s %s 500 (%.0f ms) %s — error tak tertangani", method, path, ms,
                      getattr(request.state, "actor", "tamu"))
        return JSONResponse(
            {"detail": "Terjadi kesalahan di server. Coba lagi.", "request_id": rid},
            status_code=500,
            headers={"X-Request-ID": rid},
        )
    ms = (time.perf_counter() - started) * 1000
    status = response.status_code
    level = 40 if status >= 500 else 30 if status >= 400 else 20  # ERROR / WARNING / INFO
    if path != "/api/health":
        log.log(level, "← %s %s %d (%.0f ms) %s ip=%s", method, path, status, ms,
                getattr(request.state, "actor", "tamu"), client_ip(request))
    response.headers["X-Request-ID"] = rid
    return response


@app.exception_handler(StarletteHTTPException)
async def log_http_error(request: Request, exc: StarletteHTTPException):
    """Cetak alasan penolakan (mis. password salah, kursi terisi) agar terlihat di terminal."""
    if exc.status_code >= 400 and exc.status_code != 404:
        cause = exc.__cause__
        # Tampilkan sebab asli hanya jika menambah informasi (mis. pesan error SMTP/database).
        extra = f" ← {type(cause).__name__}: {cause}" if cause and str(cause) not in str(exc.detail) else ""
        log.log(40 if exc.status_code >= 500 else 30, "%d %s%s", exc.status_code, exc.detail, extra)
    return await http_exception_handler(request, exc)


@app.exception_handler(RequestValidationError)
async def log_validation_error(request: Request, exc: RequestValidationError):
    problems = "; ".join(
        f"{'.'.join(str(p) for p in e.get('loc', []))}: {e.get('msg')}" for e in exc.errors()[:5]
    )
    log.warning("422 input tidak valid: %s", problems)
    return await request_validation_exception_handler(request, exc)


def _set_cookie(response: Response, name: str, value: str, seconds: int) -> None:
    response.set_cookie(
        name,
        value,
        httponly=True,
        samesite="lax",
        max_age=seconds,
        secure=bool(os.getenv("VERCEL")) or os.getenv("COOKIE_SECURE") == "1",
    )


def session_id(response: Response, session: str | None = Cookie(default=None)) -> str:
    if not chat.valid_session_id(session):
        session = chat.new_session_id()
        _set_cookie(response, "session", session, 86400)
    return session


def client_ip(request: Request) -> str:
    """IP pengunjung untuk batas gagal login.

    Header x-forwarded-for hanya dipercaya di Vercel, yang menimpanya dengan IP asli sehingga
    tidak bisa dipalsukan pengunjung. Di lokal semua permintaan lewat proxy Next.js (127.0.0.1).
    """
    if os.getenv("VERCEL"):
        forwarded = request.headers.get("x-forwarded-for", "")
        if forwarded.split(",")[0].strip():
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


# Dua sesi yang benar-benar terpisah: situs penumpang dan panel petugas memakai cookie
# berbeda, jadi penumpang dan petugas bisa masuk bersamaan di satu browser tanpa saling
# menimpa. Sesi situs hanya berlaku untuk penumpang, sesi panel hanya untuk staf/admin.
SITE_COOKIE, OPS_COOKIE = "auth", "ops_auth"
SITE_ROLES, OPS_ROLES = ("passenger",), ("staff", "admin")


def _user_from(request: Request, token: str | None, roles: tuple) -> dict | None:
    if not token:
        return None
    conn = database()
    try:
        user = auth.user_for(conn, token)
    finally:
        conn.close()
    if not user or user["role"] not in roles:
        return None
    # dibaca middleware log; contextvar dari thread dependency tidak terbawa keluar
    request.state.actor = logs.user_label(user)
    return user


def current_user(
    request: Request, token: str | None = Cookie(default=None, alias=SITE_COOKIE)
) -> dict | None:
    """Penumpang yang masuk di situs."""
    return _user_from(request, token, SITE_ROLES)


def ops_user(
    request: Request, token: str | None = Cookie(default=None, alias=OPS_COOKIE)
) -> dict | None:
    """Staf atau admin yang masuk di panel petugas."""
    return _user_from(request, token, OPS_ROLES)


def require(permission: str):
    """Dependency: 401 jika belum login, 403 jika peran tidak berhak. Izin "book" memakai
    sesi situs; izin lain memakai sesi panel petugas."""
    source = current_user if permission == "book" else ops_user

    def check(user: dict | None = Depends(source)) -> dict:
        if not user:
            raise HTTPException(401, "Silakan masuk dulu")
        if not auth.allowed(user["role"], permission):
            raise HTTPException(403, "Akun Anda tidak punya akses ke fitur ini")
        return user

    return check


def passenger(user: dict = Depends(require("book"))) -> str:
    """Pemilik booking untuk endpoint penumpang."""
    return auth.owner_of(user, "")


def with_bookings(owner: str, action):
    conn = database()
    try:
        return action(Bookings(conn, owner))
    except BookingError as e:
        raise HTTPException(409, str(e)) from e
    finally:
        conn.close()


class Message(BaseModel):
    message: str


class Hold(BaseModel):
    flight_id: str
    seats: list[str]


class Payment(BaseModel):
    names: dict[str, str]
    accept_exit_row: bool = False


@app.get("/api/health")
def health():
    return {"ok": True}


class Credentials(BaseModel):
    username: str  # email penumpang atau username petugas
    password: str


class Registration(BaseModel):
    email: str
    password: str


class Verification(BaseModel):
    token: str


WRONG_DOOR = {
    "site": "Akun petugas masuk lewat panel petugas (/admin).",
    "ops": "Akun penumpang tidak punya akses ke panel petugas.",
}


def sign_in(response: Response, guest_session: str | None, action, scope: str = "site") -> dict:
    """Jalankan masuk atau verifikasi email, lalu mulai sesi login di situs atau panel."""
    roles, cookie = (SITE_ROLES, SITE_COOKIE) if scope == "site" else (OPS_ROLES, OPS_COOKIE)
    conn = database()
    try:
        user = action(conn)
        if user["role"] not in roles:
            raise HTTPException(403, WRONG_DOOR[scope])
        token = auth.start_session(conn, user["id"])
        if guest_session:
            auth.claim_guest_bookings(conn, guest_session, user)
    except auth.AuthError as e:
        raise HTTPException(e.status, e.message) from e
    finally:
        conn.close()
    log.info("Masuk %s: %s", "situs" if scope == "site" else "panel petugas", logs.user_label(user))
    _set_cookie(response, cookie, token, auth.SESSION_DAYS * 86400)
    return {"user": {"username": user["username"], "role": user["role"]}}


def send_verification(email: str, action) -> dict:
    """Buat token verifikasi lalu kirim lewat email. Akun baru dihapus lagi jika email gagal
    terkirim, agar alamat itu bisa didaftarkan ulang."""
    conn = database()
    try:
        user, token = action(conn)
        try:
            mailer.send_verification(email, token)
        except mailer.MailError as e:
            with conn:
                conn.execute("DELETE FROM email_tokens WHERE user_id = ?", (user["id"],))
                if user.get("new"):
                    conn.execute("DELETE FROM users WHERE id = ?", (user["id"],))
            raise HTTPException(503, f"{e}. Coba lagi nanti.") from e
    except auth.AuthError as e:
        raise HTTPException(e.status, e.message) from e
    finally:
        conn.close()
    return {"sent": True, "email": user["username"]}


@app.post("/api/auth/register")
def register(body: Registration):
    def create(conn):
        user, token = auth.register(conn, body.email, body.password)
        return {**user, "new": True}, token

    return send_verification(body.email.strip().lower(), create)


@app.post("/api/auth/resend")
def resend_verification(body: Credentials, request: Request):
    ip = client_ip(request)
    return send_verification(
        body.username.strip().lower(),
        lambda conn: auth.resend_verification(conn, body.username, body.password, ip=ip),
    )


@app.post("/api/auth/verify")
def verify_email(body: Verification, response: Response, session: str = Depends(session_id)):
    return sign_in(response, session, lambda c: auth.verify_email(c, body.token))


@app.post("/api/auth/login")
def login(
    body: Credentials,
    request: Request,
    response: Response,
    session: str = Depends(session_id),
):
    ip = client_ip(request)
    return sign_in(
        response, session, lambda c: auth.authenticate(c, body.username, body.password, ip=ip)
    )


def with_ops(action):
    conn = database()
    try:
        return action(conn)
    except (ops.OpsError, auth.AuthError) as e:
        raise HTTPException(e.status, e.message) from e
    finally:
        conn.close()


class Decision(BaseModel):
    approve: bool


class Scan(BaseModel):
    content: str


class StaffAccount(BaseModel):
    username: str
    password: str
    role: str


class Disabled(BaseModel):
    disabled: bool


@app.get("/api/ops/overview")
def ops_overview(user: dict = Depends(require("view_ops"))):
    return with_ops(ops.overview)


@app.post("/api/ops/requests/{code}")
def ops_decide(code: str, body: Decision, user: dict = Depends(require("handle_requests"))):
    with_ops(lambda c: ops.decide_cancellation(c, user["username"], code, body.approve))
    return {"ok": True}


@app.post("/api/ops/verify")
def ops_verify(body: Scan, user: dict = Depends(require("handle_requests"))):
    return with_ops(lambda c: ops.check_boarding_pass(c, user["username"], body.content))


@app.get("/api/ops/users")
def ops_users(user: dict = Depends(require("manage"))):
    return with_ops(ops.list_users)


@app.post("/api/ops/users")
def ops_create_user(body: StaffAccount, user: dict = Depends(require("manage"))):
    return with_ops(
        lambda c: ops.create_staff(c, user["username"], body.username, body.password, body.role)
    )


@app.post("/api/ops/users/{username}/disabled")
def ops_disable(username: str, body: Disabled, user: dict = Depends(require("manage"))):
    with_ops(lambda c: ops.set_user_disabled(c, user["username"], username, body.disabled))
    return {"ok": True}


@app.get("/api/ops/audit")
def ops_audit(user: dict = Depends(require("manage"))):
    return with_ops(lambda c: {"entries": ops.audit_entries(c)})


class Delay(BaseModel):
    minutes: int
    note: str = ""


class Reschedule(BaseModel):
    flight_id: str


@app.post("/api/ops/flights/{flight_id}/delay")
def ops_delay(flight_id: str, body: Delay, user: dict = Depends(require("manage"))):
    with_ops(lambda c: ops.change_delay(c, user["username"], flight_id, body.minutes, body.note))
    return {"ok": True}


@app.get("/api/bookings/{code}/reschedule-options")
def reschedule_options(code: str, owner: str = Depends(passenger)):
    return with_bookings(owner, lambda b: delays.options(b, code))


@app.post("/api/bookings/{code}/reschedule")
def reschedule_propose(code: str, body: Reschedule, owner: str = Depends(passenger)):
    return with_bookings(owner, lambda b: delays.propose(b, code, body.flight_id))


@app.post("/api/bookings/{code}/reschedule/confirm")
def reschedule_confirm(code: str, owner: str = Depends(passenger)):
    return with_bookings(owner, lambda b: delays.confirm(b, code))


@app.delete("/api/bookings/{code}/reschedule")
def reschedule_discard(code: str, owner: str = Depends(passenger)):
    return with_bookings(owner, lambda b: delays.discard(b, code))


def end_session(token: str | None) -> None:
    conn = database()
    try:
        auth.end_session(conn, token)
    finally:
        conn.close()


def public(user: dict | None) -> dict:
    return {"user": {"username": user["username"], "role": user["role"]} if user else None}


@app.post("/api/auth/logout")
def logout(response: Response, token: str | None = Cookie(default=None, alias=SITE_COOKIE)):
    """Keluar dari situs saja; sesi panel petugas tidak tersentuh."""
    end_session(token)
    response.delete_cookie(SITE_COOKIE)
    response.delete_cookie("session")  # percakapan tidak diwariskan ke pengguna berikutnya
    return {"ok": True}


@app.get("/api/auth/me")
def me(user: dict | None = Depends(current_user)):
    return public(user)


@app.post("/api/ops/login")
def ops_login(body: Credentials, request: Request, response: Response):
    ip = client_ip(request)
    return sign_in(
        response, None, lambda c: auth.authenticate(c, body.username, body.password, ip=ip), "ops"
    )


@app.post("/api/ops/logout")
def ops_logout(response: Response, token: str | None = Cookie(default=None, alias=OPS_COOKIE)):
    """Keluar dari panel petugas saja; sesi penumpang di situs tidak tersentuh."""
    end_session(token)
    response.delete_cookie(OPS_COOKIE)
    return {"ok": True}


@app.get("/api/ops/me")
def ops_me(user: dict | None = Depends(ops_user)):
    return public(user)


@app.post("/api/chat")
def send(
    body: Message,
    session: str = Depends(session_id),
    user: dict | None = Depends(current_user),
):
    with lock:
        conn = database()
        try:
            return chat.handle(conn, app.state.client, session, body.message, user)
        except chat.Rejected as e:
            raise HTTPException(e.status, e.message) from e
        finally:
            conn.close()


@app.get("/api/flights/{flight_id}/seats")
def seat_map(
    flight_id: str,
    session: str = Depends(session_id),
    user: dict | None = Depends(current_user),
):
    conn = database()
    try:
        view = FlightTools(conn, session_id=auth.owner_of(user, session)).seat_map_view(flight_id)
    finally:
        conn.close()
    if "error" in view:
        raise HTTPException(404, view["error"])
    return view


@app.get("/api/bookings")
def my_bookings(owner: str = Depends(passenger)):
    return {"bookings": with_bookings(owner, lambda b: b.mine())}


@app.post("/api/holds")
def hold(body: Hold, owner: str = Depends(passenger)):
    return with_bookings(owner, lambda b: b.hold(body.flight_id, body.seats))


@app.delete("/api/holds")
def release(owner: str = Depends(passenger)):
    return with_bookings(owner, lambda b: b.cancel_hold())


@app.post("/api/bookings/{code}/pay")
def pay(code: str, body: Payment, owner: str = Depends(passenger)):
    return with_bookings(owner, lambda b: b.pay(code, body.names, body.accept_exit_row))


class Lookup(BaseModel):
    code: str
    last_name: str


class SeatChange(BaseModel):
    old_seat: str
    new_seat: str


class ChangeConfirm(BaseModel):
    accept_exit_row: bool = False


class Cancellation(BaseModel):
    reason: str


@app.post("/api/lookup")
def find_booking(body: Lookup, owner: str = Depends(passenger)):
    return with_bookings(owner, lambda b: aftersales.lookup(b, body.code, body.last_name))


@app.post("/api/bookings/{code}/seat-change")
def propose_change(code: str, body: SeatChange, owner: str = Depends(passenger)):
    return with_bookings(
        owner,
        lambda b: aftersales.propose_seat_change(b, code, body.old_seat, body.new_seat),
    )


@app.post("/api/bookings/{code}/seat-change/confirm")
def confirm_change(code: str, body: ChangeConfirm, owner: str = Depends(passenger)):
    return with_bookings(
        owner, lambda b: aftersales.confirm_seat_change(b, code, body.accept_exit_row)
    )


@app.delete("/api/bookings/{code}/seat-change")
def discard_change(code: str, owner: str = Depends(passenger)):
    return with_bookings(owner, lambda b: aftersales.discard_seat_change(b, code))


@app.post("/api/bookings/{code}/cancel-request")
def cancel_request(code: str, body: Cancellation, owner: str = Depends(passenger)):
    return with_bookings(owner, lambda b: aftersales.request_cancellation(b, code, body.reason))


class CheckIn(BaseModel):
    declare_safe: bool = False


class Extras(BaseModel):
    seat: str
    baggage_kg: int = 0
    meal: str = ""


@app.post("/api/bookings/{code}/check-in")
def do_check_in(code: str, body: CheckIn, owner: str = Depends(passenger)):
    return with_bookings(owner, lambda b: checkin.check_in(b, code, body.declare_safe))


@app.post("/api/bookings/{code}/extras")
def propose_extra(code: str, body: Extras, owner: str = Depends(passenger)):
    return with_bookings(
        owner, lambda b: checkin.propose_extras(b, code, body.seat, body.baggage_kg, body.meal)
    )


@app.post("/api/bookings/{code}/extras/confirm")
def confirm_extra(code: str, owner: str = Depends(passenger)):
    return with_bookings(owner, lambda b: checkin.confirm_extras(b, code))


@app.delete("/api/bookings/{code}/extras")
def discard_extra(code: str, owner: str = Depends(passenger)):
    return with_bookings(owner, lambda b: checkin.discard_extras(b, code))


@app.post("/api/reset")
def reset(response: Response):
    """Chat baru. Booking milik akun, jadi tidak ada yang dilepas."""
    response.delete_cookie("session")
    return {"ok": True}
