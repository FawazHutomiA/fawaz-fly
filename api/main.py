"""API Fawaz Fly.

Jalankan: python -m uvicorn main:app --reload --env-file .env --port 8000
"""

import os
import threading
from contextlib import asynccontextmanager

from fastapi import Cookie, Depends, FastAPI, HTTPException, Response
from pydantic import BaseModel

import aftersales
import chat
import checkin
from agent import create_client
from bookings import BookingError, Bookings
from db import connect, database_url
from schedule import ensure_schedule
from tools import FlightTools

lock = threading.Lock()  # satu pesan chat diproses pada satu waktu


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")):
        raise RuntimeError("GEMINI_API_KEY belum diisi")
    if os.getenv("VERCEL") and not database_url().startswith("postgres"):
        raise RuntimeError("Di Vercel, DATABASE_URL (PostgreSQL) wajib diisi")
    app.state.client = create_client()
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


def session_id(response: Response, session: str | None = Cookie(default=None)) -> str:
    if not chat.valid_session_id(session):
        session = chat.new_session_id()
        response.set_cookie(
            "session",
            session,
            httponly=True,
            samesite="lax",
            max_age=86400,
            secure=bool(os.getenv("VERCEL")) or os.getenv("COOKIE_SECURE") == "1",
        )
    return session


def with_bookings(session: str, action):
    conn = database()
    try:
        return action(Bookings(conn, session))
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


@app.post("/api/chat")
def send(body: Message, session: str = Depends(session_id)):
    with lock:
        conn = database()
        try:
            return chat.handle(conn, app.state.client, session, body.message)
        except chat.Rejected as e:
            raise HTTPException(e.status, e.message) from e
        finally:
            conn.close()


@app.get("/api/flights/{flight_id}/seats")
def seat_map(flight_id: str, session: str = Depends(session_id)):
    conn = database()
    try:
        view = FlightTools(conn, session_id=session).seat_map_view(flight_id)
    finally:
        conn.close()
    if "error" in view:
        raise HTTPException(404, view["error"])
    return view


@app.get("/api/bookings")
def my_bookings(session: str = Depends(session_id)):
    return {"bookings": with_bookings(session, lambda b: b.mine())}


@app.post("/api/holds")
def hold(body: Hold, session: str = Depends(session_id)):
    return with_bookings(session, lambda b: b.hold(body.flight_id, body.seats))


@app.delete("/api/holds")
def release(session: str = Depends(session_id)):
    return with_bookings(session, lambda b: b.cancel_hold())


@app.post("/api/bookings/{code}/pay")
def pay(code: str, body: Payment, session: str = Depends(session_id)):
    return with_bookings(session, lambda b: b.pay(code, body.names, body.accept_exit_row))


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
def find_booking(body: Lookup, session: str = Depends(session_id)):
    return with_bookings(session, lambda b: aftersales.lookup(b, body.code, body.last_name))


@app.post("/api/bookings/{code}/seat-change")
def propose_change(code: str, body: SeatChange, session: str = Depends(session_id)):
    return with_bookings(
        session,
        lambda b: aftersales.propose_seat_change(b, code, body.old_seat, body.new_seat),
    )


@app.post("/api/bookings/{code}/seat-change/confirm")
def confirm_change(code: str, body: ChangeConfirm, session: str = Depends(session_id)):
    return with_bookings(
        session, lambda b: aftersales.confirm_seat_change(b, code, body.accept_exit_row)
    )


@app.delete("/api/bookings/{code}/seat-change")
def discard_change(code: str, session: str = Depends(session_id)):
    return with_bookings(session, lambda b: aftersales.discard_seat_change(b, code))


@app.post("/api/bookings/{code}/cancel-request")
def cancel_request(code: str, body: Cancellation, session: str = Depends(session_id)):
    return with_bookings(session, lambda b: aftersales.request_cancellation(b, code, body.reason))


class CheckIn(BaseModel):
    declare_safe: bool = False


class Extras(BaseModel):
    seat: str
    baggage_kg: int = 0
    meal: str = ""


@app.post("/api/bookings/{code}/check-in")
def do_check_in(code: str, body: CheckIn, session: str = Depends(session_id)):
    return with_bookings(session, lambda b: checkin.check_in(b, code, body.declare_safe))


@app.post("/api/bookings/{code}/extras")
def propose_extra(code: str, body: Extras, session: str = Depends(session_id)):
    return with_bookings(
        session, lambda b: checkin.propose_extras(b, code, body.seat, body.baggage_kg, body.meal)
    )


@app.post("/api/bookings/{code}/extras/confirm")
def confirm_extra(code: str, session: str = Depends(session_id)):
    return with_bookings(session, lambda b: checkin.confirm_extras(b, code))


@app.delete("/api/bookings/{code}/extras")
def discard_extra(code: str, session: str = Depends(session_id)):
    return with_bookings(session, lambda b: checkin.discard_extras(b, code))


@app.post("/api/reset")
def reset(response: Response, session: str | None = Cookie(default=None)):
    if chat.valid_session_id(session):
        with_bookings(session, lambda b: b.cancel_hold())  # jangan tinggalkan kursi tertahan
    response.delete_cookie("session")
    return {"ok": True}
