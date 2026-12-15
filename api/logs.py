"""Log terminal yang mudah ditelusuri.

Setiap permintaan HTTP mendapat ID pendek (mis. `a1b2c3d4`). ID itu dicetak di semua baris log
selama permintaan berjalan, dikirim balik di header `X-Request-ID`, dan ikut di body error 500,
sehingga keluhan pengguna bisa dicocokkan dengan baris log yang tepat.

Contoh:
    11:20:03 INFO  [a1b2c3d4] → POST /api/chat ip=127.0.0.1
    11:20:04 INFO  [a1b2c3d4]   tool search_flights {"origin": "CGK", ...} → 3 penerbangan (210 ms)
    11:20:05 INFO  [a1b2c3d4] ← POST /api/chat 200 (1843 ms) user=#7 passenger

Atur detail dengan LOG_LEVEL (DEBUG, INFO, WARNING). Bawaan INFO.
"""

import json
import logging
import os
import secrets
import sys
from contextvars import ContextVar

request_id: ContextVar[str] = ContextVar("request_id", default="-")

log = logging.getLogger("fawaz-fly")


class _Context(logging.Filter):
    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = request_id.get()
        return True


def setup() -> None:
    """Pasang format log sekali. Aman dipanggil berulang (mis. saat reload)."""
    if getattr(log, "_configured", False):
        return
    handler = logging.StreamHandler(sys.stderr)
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)-5s [%(request_id)s] %(message)s", "%H:%M:%S")
    )
    handler.addFilter(_Context())
    log.addHandler(handler)
    # Saat unittest berjalan, log disembunyikan agar keluaran tes tetap bersih.
    default = "CRITICAL" if "unittest" in sys.argv[0] else "INFO"
    log.setLevel(os.getenv("LOG_LEVEL", default).upper())
    log.propagate = False
    log._configured = True  # type: ignore[attr-defined]
    # Baris akses bawaan uvicorn diganti baris permintaan di atas yang lebih lengkap.
    logging.getLogger("uvicorn.access").disabled = True


def new_request_id(incoming: str | None = None) -> str:
    """Pakai ID dari proxy jika ada (mis. x-vercel-id), selain itu buat baru."""
    rid = (incoming or "").split("::")[-1][:24] or secrets.token_hex(4)
    request_id.set(rid)
    return rid


def user_label(user: dict | None) -> str:
    """mis. `user=#7b4406 passenger`: tanpa email; 6 karakter awal ID akun cukup untuk dicari."""
    return f"user=#{str(user['id'])[:6]} {user['role']}" if user else "tamu"


def short(value, limit: int = 160) -> str:
    """Ringkas argumen tool untuk log; nama penumpang dan kata sandi tidak ikut tercetak."""
    if isinstance(value, dict):
        value = {k: ("***" if k in ("names", "password", "passengers") else v) for k, v in value.items()}
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, default=str)
    return text if len(text) <= limit else text[: limit - 1] + "…"


def summarize(result) -> str:
    """Ringkasan hasil tool satu baris."""
    if not isinstance(result, dict):
        return short(result, 80)
    if result.get("error"):
        return f"GAGAL: {short(result['error'], 120)}"
    for key, label in (("flights", "penerbangan"), ("options", "pilihan"), ("results", "hasil"),
                       ("chunks", "potongan aturan"), ("seats", "kursi")):
        if isinstance(result.get(key), list):
            return f"{len(result[key])} {label}"
    if result.get("code"):
        return f"booking {result['code']} {result.get('status', '')}".strip()
    return "ok"
