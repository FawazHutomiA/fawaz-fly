# Fawaz Fly

Asisten maskapai **fiktif** berbasis AI agent. Proyek portofolio; seluruh data simulasi.

## Status: Sprint 2 (lokal)

Cari penerbangan, info dan rekomendasi kursi, peta kursi interaktif, tahan kursi 10 menit,
pembayaran **simulasi**, dan kode booking. Deploy belum dilakukan.

Aturan booking:

- Satu sesi punya satu tahanan, maksimal 4 kursi. Tahanan baru mengganti yang lama.
- Anti double booking dijamin `PRIMARY KEY (flight_id, seat)` dalam satu transaksi.
- Pembayaran hanya lewat tombol. Agent tidak punya tool bayar.
- Nama penumpang diisi di formulir dan tidak dikirim ke model.
- Kursi pintu darurat tidak bisa ditahan agent dan butuh persetujuan saat bayar.
- Booking terikat pada sesi browser (cookie, 24 jam).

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
| `api/bookings.py` | Tahan kursi, pembayaran simulasi, kode booking |
| `api/agent.py` | Agent loop dan system prompt |
| `api/chat.py` | Sesi, riwayat, batas pemakaian |
| `api/main.py` | Endpoint FastAPI |
| `web/app/page.tsx` | Halaman chat |
| `web/components/` | Kartu penerbangan dan peta kursi |

## Batasan

- Satu worker, pesan diproses bergantian.
- Kursi terisi dibuat acak (simulasi).
- Free tier Gemini: isi chat dapat dipakai Google dan ditinjau manusia. Pakai data dummy.
