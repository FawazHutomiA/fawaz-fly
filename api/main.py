"""API Fawaz Fly.

Jalankan: python -m uvicorn main:app --reload --env-file .env --port 8000
"""

import os
import threading
from contextlib import asynccontextmanager

from fastapi import Cookie, FastAPI, HTTPException, Response
from pydantic import BaseModel

import chat
from agent import create_client
from db import connect
from schedule import ensure_schedule
from tools import FlightTools

lock = threading.Lock()  # satu pesan diproses pada satu waktu (satu worker)


@asynccontextmanager
async def lifespan(app: FastAPI):
    if not (os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")):
        raise RuntimeError("GEMINI_API_KEY belum diisi di .env")
    app.state.client = create_client()
    yield


app = FastAPI(title="Fawaz Fly API", lifespan=lifespan)


def database():
    conn = connect(os.getenv("DB_PATH", "fawazfly.db"))
    ensure_schedule(conn)
    return conn


class Message(BaseModel):
    message: str


@app.get("/api/health")
def health():
    return {"ok": True}


@app.post("/api/chat")
def send(body: Message, response: Response, session: str | None = Cookie(default=None)):
    if not chat.valid_session_id(session):
        session = chat.new_session_id()
        response.set_cookie(
            "session",
            session,
            httponly=True,
            samesite="lax",
            max_age=86400,
            secure=os.getenv("COOKIE_SECURE") == "1",
        )
    with lock:
        conn = database()
        try:
            return chat.handle(conn, app.state.client, session, body.message)
        except chat.Rejected as e:
            raise HTTPException(e.status, e.message) from e
        finally:
            conn.close()


@app.get("/api/flights/{flight_id}/seats")
def seat_map(flight_id: str):
    conn = database()
    try:
        view = FlightTools(conn).seat_map_view(flight_id)
    finally:
        conn.close()
    if "error" in view:
        raise HTTPException(404, view["error"])
    return view


@app.post("/api/reset")
def reset(response: Response):
    response.delete_cookie("session")
    return {"ok": True}
