"""Sesi chat, batas pemakaian, dan riwayat. Tidak bergantung pada FastAPI."""

import json
import logging
import re
import secrets
from datetime import datetime, timedelta, timezone

from agent import FALLBACK, reply
from retrieval import GeminiEmbedder, cite
from tools import FlightTools

MAX_LENGTH = 500
MAX_PER_SESSION_PER_HOUR = 30
MAX_PER_DAY = 200  # total semua pengunjung, pelindung kuota
MAX_TURNS_KEPT = 10
log = logging.getLogger("fawaz-fly")


class Rejected(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status, self.message = status, message


def new_session_id() -> str:
    return secrets.token_urlsafe(24)


def valid_session_id(value: str | None) -> bool:
    return bool(value) and re.fullmatch(r"[A-Za-z0-9_-]{32}", value) is not None


def _since(**delta) -> str:
    return (datetime.now(timezone.utc) - timedelta(**delta)).strftime("%Y-%m-%d %H:%M:%S")


def _record_usage(conn, session_id: str) -> None:
    count = "SELECT COUNT(*) FROM usage_log WHERE created > ?"
    if conn.execute(count, (_since(days=1),)).fetchone()[0] >= MAX_PER_DAY:
        raise Rejected(429, "Kuota demo hari ini sudah habis. Coba lagi besok.")
    mine = conn.execute(count + " AND session_id = ?", (_since(hours=1), session_id))
    if mine.fetchone()[0] >= MAX_PER_SESSION_PER_HOUR:
        raise Rejected(429, "Terlalu banyak pesan. Coba lagi nanti.")
    with conn:
        conn.execute("INSERT INTO usage_log VALUES (?, ?)", (session_id, _since()))


def _trim(history: list) -> list:
    """Simpan beberapa giliran terakhir, dipotong tepat di awal pesan pengguna."""
    starts = [i for i, step in enumerate(history) if step.get("type") == "user_input"]
    return history[starts[-MAX_TURNS_KEPT] :] if len(starts) > MAX_TURNS_KEPT else history


def handle(conn, client, session_id: str, message: str) -> dict:
    """Pemanggil wajib menjalankan fungsi ini bergantian (lihat kunci di main.py)."""
    message = message.strip()
    if not message or len(message) > MAX_LENGTH:
        raise Rejected(400, f"Pesan harus 1 sampai {MAX_LENGTH} karakter.")
    _record_usage(conn, session_id)
    row = conn.execute("SELECT history FROM chat_sessions WHERE id = ?", (session_id,)).fetchone()
    history, trace = json.loads(row[0]) if row else [], []
    try:
        embedder = GeminiEmbedder(client) if hasattr(client, "models") else None
        tools = FlightTools(conn, session_id=session_id, embedder=embedder)
        text = reply(client, tools, history, message, trace)
    except Exception:  # detail error hanya di log, tidak dikirim ke pengunjung
        log.exception("Agent gagal")
        return {"reply": FALLBACK, "trace": trace, "sources": []}
    with conn:
        conn.execute(
            "INSERT INTO chat_sessions (id, history) VALUES (?, ?) "
            "ON CONFLICT (id) DO UPDATE SET history = excluded.history",
            (session_id, json.dumps(_trim(history))),
        )
    text, sources = cite(text, trace)
    return {"reply": text, "trace": trace, "sources": sources}
