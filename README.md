# Fawaz Fly

Asisten maskapai **fiktif** berbasis AI agent. Proyek portofolio; seluruh data simulasi.

## Status: Sprint 1

Cari penerbangan, info kursi, rekomendasi kursi, dan peta kursi (lihat saja) lewat web chat.
Pemesanan dan pembayaran belum ada.

## Arsitektur

```text
Browser -> web/ (Next.js) -> api/ (FastAPI, agent loop) -> Gemini (gemini-3.5-flash-lite)
                                   -> SQLite (PostgreSQL di Sprint 2)
```

## Menjalankan (PowerShell, dua terminal)

Terminal 1, backend:

```powershell
cd "$HOME\Documents\fawaz-fly\api"
```

```powershell
python -m venv .venv
```

```powershell
.\.venv\Scripts\python -m pip install -r requirements.txt
```

```powershell
Copy-Item .env.example .env
```

Isi `GEMINI_API_KEY` di `.env` (jalankan `Copy-Item` sekali saja), lalu:

```powershell
.\.venv\Scripts\python -m uvicorn main:app --env-file .env --port 8000
```

Terminal 2, frontend:

```powershell
cd "$HOME\Documents\fawaz-fly\web"
```

```powershell
pnpm install
```

```powershell
pnpm dev
```

Jika pnpm melaporkan build script yang diblokir, jalankan `pnpm approve-builds`, tinjau daftarnya,
lalu ulangi `pnpm install`.

Buka http://localhost:3000

## Tes backend (tanpa API key)

```powershell
cd "$HOME\Documents\fawaz-fly\api"; .\.venv\Scripts\python -m unittest -v
```

## Struktur

| File | Isi |
|---|---|
| `api/seats.py` | Tata letak, harga, rekomendasi kursi |
| `api/schedule.py` | Jadwal simulasi 14 hari |
| `api/tools.py` | Tools agent |
| `api/agent.py` | Agent loop dan system prompt |
| `api/chat.py` | Sesi, riwayat, batas pemakaian |
| `api/main.py` | Endpoint FastAPI |
| `web/app/page.tsx` | Halaman chat |
| `web/components/` | Kartu penerbangan dan peta kursi |

## Batasan

- Satu worker, pesan diproses bergantian.
- Kursi terisi dibuat acak (simulasi).
- Free tier Gemini: isi chat dapat dipakai Google dan ditinjau manusia. Pakai data dummy.
