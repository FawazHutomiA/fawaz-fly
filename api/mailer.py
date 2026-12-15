"""Kirim email verifikasi lewat Gmail SMTP (App Password).

Variabel lingkungan:
- GMAIL_USER: alamat Gmail pengirim.
- GMAIL_APP_PASSWORD: App Password Gmail (bukan password akun).
- APP_URL: alamat frontend untuk link verifikasi, tanpa garis miring di akhir.

Di komputer lokal tanpa GMAIL_USER, link verifikasi dicetak ke terminal server.
Di Vercel tanpa pengaturan itu, pendaftaran ditolak agar link tidak masuk ke log.
"""

import os
import smtplib
from email.message import EmailMessage
from urllib.parse import quote

from logs import log

SMTP_HOST, SMTP_PORT = "smtp.gmail.com", 465


class MailError(Exception):
    pass


def app_url() -> str:
    url = os.getenv("APP_URL", "").rstrip("/")
    if not url and os.getenv("VERCEL"):
        raise MailError("APP_URL belum diatur")
    return url or "http://localhost:3000"


def mask(email: str) -> str:
    """bu***@example.com: cukup untuk menelusuri, tanpa mencetak alamat lengkap di log."""
    name, _, domain = email.partition("@")
    return f"{name[:2]}***@{domain}"


def verification_link(token: str) -> str:
    return f"{app_url()}/verify?token={quote(token)}"


def send_verification(email: str, token: str) -> None:
    link = verification_link(token)
    sender = os.getenv("GMAIL_USER", "")
    password = os.getenv("GMAIL_APP_PASSWORD", "")
    if not (sender and password):
        if os.getenv("VERCEL"):
            raise MailError("Pengiriman email belum diatur")
        log.info("Email belum diatur (lokal). Link verifikasi untuk %s: %s", mask(email), link)
        return

    message = EmailMessage()
    message["Subject"] = "Verifikasi email akun Fawaz Fly"
    message["From"] = f"Fawaz Fly <{sender}>"
    message["To"] = email
    message.set_content(
        "Halo,\n\n"
        "Klik link berikut untuk memverifikasi email akun Fawaz Fly Anda:\n"
        f"{link}\n\n"
        "Link berlaku 24 jam. Abaikan email ini jika Anda tidak mendaftar."
    )
    message.add_alternative(
        f"""<div style="font-family:Arial,sans-serif;color:#0b1b4d;max-width:480px">
<h2 style="margin:0 0 12px">Verifikasi email Anda</h2>
<p>Klik tombol di bawah untuk mengaktifkan akun Fawaz Fly Anda.</p>
<p><a href="{link}" style="display:inline-block;background:#2418e8;color:#fff;padding:12px 20px;
border-radius:10px;text-decoration:none;font-weight:bold">Verifikasi email</a></p>
<p style="color:#6b7390;font-size:13px">Link berlaku 24 jam. Abaikan email ini jika Anda tidak
mendaftar.</p>
</div>""",
        subtype="html",
    )
    try:
        with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT, timeout=15) as smtp:
            smtp.login(sender, password)
            smtp.send_message(message)
    except (OSError, smtplib.SMTPException) as e:
        log.error("Gagal kirim email verifikasi ke %s lewat %s:%s: %s: %s",
                  mask(email), SMTP_HOST, SMTP_PORT, type(e).__name__, e)
        raise MailError("Email verifikasi gagal dikirim") from e
    log.info("Email verifikasi terkirim ke %s", mask(email))
