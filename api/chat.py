"""Sesi chat, batas pemakaian, dan riwayat. Tidak bergantung pada FastAPI."""

import json
import logging
import re
import secrets
import time
from datetime import datetime, timedelta, timezone

import auth
from agent import FALLBACK, reply
from retrieval import GeminiEmbedder, cite
from tools import FlightTools

MAX_LENGTH = 500
MAX_PER_SESSION_PER_HOUR = 30  # akun yang sudah login
MAX_GUEST_PER_HOUR = 10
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


def _record_usage(conn, owner: str, guest: bool) -> None:
    count = "SELECT COUNT(*) FROM usage_log WHERE created > ?"
    if conn.execute(count, (_since(days=1),)).fetchone()[0] >= MAX_PER_DAY:
        raise Rejected(429, "Kuota chat hari ini sudah habis. Coba lagi besok.")
    mine = conn.execute(count + " AND session_id = ?", (_since(hours=1), owner))
    if mine.fetchone()[0] >= (MAX_GUEST_PER_HOUR if guest else MAX_PER_SESSION_PER_HOUR):
        hint = " Masuk untuk kuota lebih besar." if guest else ""
        raise Rejected(429, "Terlalu banyak pesan. Coba lagi nanti." + hint)
    with conn:
        conn.execute("INSERT INTO usage_log VALUES (?, ?)", (owner, _since()))


def _history(conn, session_id: str, owner: str) -> list:
    """Riwayat percakapan browser ini. Riwayat milik akun lain tidak pernah diteruskan."""
    previous = conn.execute(
        "SELECT owner FROM chat_owners WHERE session_id = ?", (session_id,)
    ).fetchone()
    if previous and previous[0].startswith("user:") and previous[0] != owner:
        return []
    row = conn.execute("SELECT history FROM chat_sessions WHERE id = ?", (session_id,)).fetchone()
    return json.loads(row[0]) if row else []


def _trim(history: list) -> list:
    """Simpan beberapa giliran terakhir, dipotong tepat di awal pesan pengguna."""
    starts = [i for i, step in enumerate(history) if step.get("type") == "user_input"]
    return history[starts[-MAX_TURNS_KEPT] :] if len(starts) > MAX_TURNS_KEPT else history


def handle(conn, client, session_id: str, message: str, user: dict | None = None) -> dict:
    """Pemanggil wajib menjalankan fungsi ini bergantian (lihat kunci di main.py)."""
    message = message.strip()
    if not message or len(message) > MAX_LENGTH:
        raise Rejected(400, f"Pesan harus 1 sampai {MAX_LENGTH} karakter.")
    owner = auth.owner_of(user, session_id)
    _record_usage(conn, owner, guest=user is None)
    history, trace = _history(conn, session_id, owner), []
    started = time.perf_counter()
    log.info("  chat: pesan %d karakter, %s", len(message), "riwayat %d langkah" % len(history))
    try:
        embedder = GeminiEmbedder(client) if hasattr(client, "models") else None
        tools = FlightTools(
            conn, session_id=owner, embedder=embedder, role=auth.role_of(user)
        )
        text = reply(client, tools, history, message, trace)
    except Exception as e:  # detail error hanya di log, tidak dikirim ke pengunjung
        log.exception("  Agent gagal setelah %d tool [%s]: %s: %s", len(trace),
                      ", ".join(t["tool"] for t in trace) or "-", type(e).__name__, e)
        return {"reply": FALLBACK, "trace": trace, "sources": []}
    with conn:
        conn.execute(
            "INSERT INTO chat_sessions (id, history) VALUES (?, ?) "
            "ON CONFLICT (id) DO UPDATE SET history = excluded.history",
            (session_id, json.dumps(_trim(history))),
        )
        conn.execute(
            "INSERT INTO chat_owners (session_id, owner) VALUES (?, ?) "
            "ON CONFLICT (session_id) DO UPDATE SET owner = excluded.owner",
            (session_id, owner),
        )
    text, sources = cite(text, trace)
    log.info("  chat selesai: %d tool [%s], %d sumber, %d karakter balasan (%.1f s)", len(trace),
             ", ".join(t["tool"] for t in trace) or "-", len(sources), len(text),
             time.perf_counter() - started)
    return {"reply": text, "trace": trace, "sources": sources}
