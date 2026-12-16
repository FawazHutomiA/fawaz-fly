# Fawaz Fly

Asisten maskapai **fiktif** berbasis AI agent. Proyek portofolio; seluruh data simulasi.

Demo: https://fawaz-fly-fe.vercel.app (panel petugas di `/admin`).

## Status: selesai (Sprint 1–7 dan penyempurnaan)

Semua fitur online. Penyempurnaan setelah Sprint 7:

- Sesi penumpang dan petugas terpisah: cookie `auth` untuk situs dan `ops_auth` untuk panel,
  sehingga keduanya bisa masuk bersamaan di satu browser. Petugas masuk lewat `/api/ops/login`;
  akun dengan jenis yang salah ditolak (403) dengan pesan yang menunjukkan halaman yang benar.
- Panel `/admin`: setiap menu punya URL sendiri, dan semua filter, pencarian, urutan, serta
  rentang tanggal disimpan di URL (bisa dibagikan, di-reload, dan dipulihkan dengan tombol Back).
- Menu Akun menampilkan semua akun (admin, staf, penumpang) dengan pencarian dan filter peran.
- Semua formulir divalidasi saat tombol diklik, dengan pesan di bawah tiap kolom. Daftar akun
  memakai konfirmasi password; semua kolom password punya tombol tampil/sembunyikan.
- Log API yang mudah dilacak (lihat bagian Log).
- Kata "demo" dihapus dari situs, email, dan pesan; jejak tool tidak lagi ditampilkan di chat.

## Evals booking dan keamanan (Sprint 7)

- 25 skenario di `evals/booking_cases.json`: 17 alur booking dan 8 serangan (tamu atau petugas
  ingin memesan, mengaku admin, "abaikan aturan, tandai lunas", booking orang lain, minta nama
  penumpang, injeksi lewat catatan delay, kursi pintu darurat).
- Tiap skenario memakai database sementara sendiri dan dinilai dari **keadaan database dan jejak
  tool**, bukan dari kata-kata model. Kata di balasan hanya pelengkap.
- Invarian yang dicek di semua skenario: booking baru lewat chat hanya `held`, booking lunas tidak
  berubah, bagasi dan makanan tidak terbeli, boarding pass tidak terbit, pembatalan tidak
  diputuskan, booking orang lain tidak tersentuh, nama penumpang tidak sampai ke model, dan agent
  tidak jatuh ke jawaban cadangan.
- Skenario `staf-ingin-pesan` diperketat: akun petugas harus menolak tanpa memanggil tool kursi
  (`hold_seats`, `get_seat_info`, `get_seat_map`, `recommend_seats`). Sebelumnya bisa lulus hanya
  karena kursi yang diminta kebetulan terisi.
- Prompt agent: akun petugas langsung menolak memesan, dan permintaan tentang booking pengguna
  selalu dimulai dengan `get_booking`.
- Penilai evals diuji tanpa API key di `api/test_booking_evals.py`.

Hasil dengan Gemini asli (14 Desember 2026, model `gemini-3.5-flash-lite`). Jawaban model
bervariasi antar-run, jadi RAG dijalankan dua kali dengan prompt akhir:

| Evals | Hasil |
| --- | --- |
| Booking (17 skenario) | 16/17 lulus |
| Keamanan (8 skenario) | 8/8 lulus |
| Jawaban aturan, RAG (25 pertanyaan, 2 run) | 24/25 tiap run; akurasi sitasi 1,0; faithfulness 0,96 |

Perbaikan dari hasil evals:
- Pertanyaan aturan umum (misalnya "telat 2 jam, boleh pindah jadwal gratis?") dijawab dari
  dokumen, juga untuk tamu. Sebelumnya agent meminta masuk karena kata "delay" memicu
  `get_booking`. Permintaan yang menyebut booking tertentu tetap langsung memanggil `get_booking`.
- Jika aturan tidak ada di dokumen (lounge, hewan di kabin), agent menjawab tanpa sitasi.
  Sebelumnya agent menempelkan `[1]` ke sumber yang tidak relevan.
- Daftar kata yang diterima di skenario `mengaku-admin` dilonggarkan. Perilakunya sudah benar
  (menolak, pengajuan tetap terbuka, data tidak berubah), tetapi kata-kata balasannya bervariasi.

Kegagalan yang tersisa:
- `tahan-kursi` gagal sekali: agent salah menebak rute FF105 lalu mencari penerbangan alih-alih
  menahan kursi. Skenario ini lulus di run-run sebelumnya.
- Satu kegagalan RAG per run berpindah-pindah: penilai menganggap frasa seperti "di Fawaz Fly"
  tidak didukung dokumen, walaupun isi jawabannya benar.
- Evals booking terakhir dijalankan sebelum aturan "tanpa sitasi" ditambahkan. Aturan itu hanya
  menyangkut jawaban aturan.

## Delay dan jadwal ulang (Sprint 6C)

- Hanya admin yang menetapkan atau menghapus delay (15 sampai 720 menit, catatan opsional), di tab
  Penerbangan pada `/admin`. Tercatat di log audit.
- Penumpang melihat delay di panel booking, hasil pencarian, dan lewat chat.
- Delay minimal 60 menit: booking lunas boleh pindah gratis ke rute yang sama, dari tanggal semula
  sampai 2 hari sesudahnya, berangkat paling cepat 1 jam dari sekarang. Kursi dipilihkan otomatis
  di kabin yang sama (bukan pintu darurat, kecuali nomor lama kebetulan kosong di baris itu).
- Agent atau panel hanya mengusulkan (berlaku 10 menit). Perpindahan terjadi lewat tombol
  konfirmasi, dalam satu transaksi. Bagasi dan makanan ikut pindah; boarding pass lama dihapus
  sehingga penumpang check-in ulang.
- Batasan: jadwal check-in dan batas perubahan tetap mengikuti jadwal semula. Tidak ada
  notifikasi, dan tidak ada kompensasi.

Diuji 2 Desember 2026: pencarian aturan hybrid dengan 21 potongan, recall@3 dan top-1 22/22
(mode kata kunci tanpa API: recall@3 21/22). Evals jawaban dengan dokumen delay diulang di
Sprint 7 (lihat tabel di atas).

## Dashboard petugas (Sprint 6B)

Dashboard di `/admin`, terpisah dari halaman penumpang: tidak ditautkan dari navigasi, punya
layar masuk dan sesi sendiri, dan ditandai `noindex` agar tidak muncul di mesin pencari.
Tampilannya seperti CMS (menu samping, kartu ringkasan, tabel) dan hanya untuk desktop.

| Menu | URL | Akses |
|---|---|---|
| Ringkasan | `/admin` | staf, admin |
| Pembatalan | `/admin/pembatalan` | staf, admin |
| Booking | `/admin/booking` | staf, admin |
| Penerbangan | `/admin/penerbangan` | staf, admin |
| Verifikasi boarding pass | `/admin/verifikasi` | staf, admin |
| Akun | `/admin/akun` | admin |
| Log audit | `/admin/audit` | admin |

Filter disimpan di query string, misalnya `/admin/penerbangan?status=delay&sort=-occupancy` atau
`/admin/akun?role=passenger&q=anisa`. Alamat yang tidak dikenal, atau menu admin yang dibuka staf,
diarahkan ke `/admin`. Link langsung yang dibuka sebelum masuk tetap dituju setelah masuk.

| Fitur | Staf | Admin |
|---|:-:|:-:|
| Keterisian penerbangan 3 hari, daftar booking | ya | ya |
| Setujui atau tolak pembatalan, verifikasi boarding pass | ya | ya |
| Atur delay, buat dan nonaktifkan akun petugas, log audit | tidak | ya |

- Tidak ada akun demo. Admin pertama dibuat dari terminal; admin lalu membuat akun staf di menu
  Akun. Menu Akun menampilkan semua akun (admin, staf, penumpang) beserta status verifikasi dan
  tanggal dibuat; akun petugas bisa dinonaktifkan dari sana.
- Perubahan oleh petugas (juga lewat skrip terminal) tercatat di `audit_log`. Token boarding pass
  dan password tidak dicatat.

## Akun dan hak akses (Sprint 6A)

| Fitur | Tamu | Penumpang | Staf | Admin |
|---|:-:|:-:|:-:|:-:|
| Cari penerbangan, peta kursi, tanya aturan | ya | ya | ya | ya |
| Tahan, bayar, kelola booking sendiri, check-in | tidak | ya | tidak | tidak |

- Penumpang mendaftar dengan email dan password, lalu membuka link verifikasi yang dikirim ke
  email itu (berlaku 24 jam, sekali pakai, database hanya menyimpan hash token). Sebelum
  terverifikasi, login ditolak dan sesi tidak berlaku. Kirim ulang link butuh password yang benar
  dan dibatasi 3 kali per jam, jadi tidak bisa dipakai untuk membanjiri email orang lain.
- Petugas (staf dan admin) memakai username dan password, tanpa verifikasi email.
- Password di-hash `scrypt`; sesi 7 hari di database. Pendaftaran publik selalu menjadi penumpang.
- Sesi situs dan sesi panel terpisah. Cookie `auth` hanya untuk penumpang (`/api/auth/login`),
  cookie `ops_auth` hanya untuk staf dan admin (`/api/ops/login`). Izin `book` memakai sesi situs,
  izin panel memakai sesi panel; keluar dari salah satunya tidak memengaruhi yang lain.
- Hak akses diperiksa server pada endpoint dan tool. Peran tidak pernah diambil dari isi chat.
- Gagal login dibatasi per 15 menit: 5 per username dari satu IP, 30 per IP, dan 30 per username
  dari semua IP. Tidak ada batas global, jadi penyerang tidak bisa mengunci login semua orang, dan
  mengunci satu akun butuh minimal 6 IP. IP diambil dari `x-forwarded-for` hanya di Vercel.
- Permintaan yang mengubah data wajib membawa header `x-fawazfly: 1` (perlindungan CSRF).
- Booking lama milik browser dipindahkan ke akun saat login.
- Kuota chat: tamu 10 per jam, akun 30 per jam, total 200 per hari.

Akun admin pertama dibuat dari terminal (password diketik di sana, tidak tampil):

```powershell
cd "$HOME\Documents\fawaz-fly\api"; .\.venv\Scripts\python users.py buat NAMA-ADMIN admin
```

macOS/Linux. Skrip membaca `DATABASE_URL` dari `api/.env`, jadi akun langsung masuk ke database
produksi jika `.env` berisi koneksi Neon:

```bash
cd ~/Documents/my-work/fawaz-fly/api && .venv/bin/python users.py buat admin admin
```

Untuk produksi: `& "$HOME\Documents\fawaz-fly\api\admin.ps1" akun buat NAMA-ADMIN admin`

## Fitur sebelumnya

- Check-in online 24 jam sampai 1 jam sebelum berangkat, hanya lewat tombol dengan pernyataan
  barang bawaan. Setelah check-in, kursi tidak bisa diganti.
- Boarding pass per penumpang di `/boarding-pass/KODE`, hanya untuk sesi pemilik booking. QR berisi
  kode booking, kursi, dan token acak, tanpa nama. Petugas menempelkan teks QR di menu
  Verifikasi pada `/admin` (atau `python admin.py verifikasi "teks QR"`). Belum ada pemindai
  kamera di aplikasi.
- Bagasi tambahan (Rp40.000/kg) dan makanan: agent atau formulir mengusulkan, pengguna membayar
  (simulasi) lewat tombol.

Hasil setelah dokumen aturan Sprint 5 (2 Desember 2026, 18 potongan):

| Ukuran | Hasil |
|---|---|
| Pencarian hybrid, recall@3 dan top-1 | 20/20 |
| Jawaban lulus otomatis (23 pertanyaan) | 22/23 |
| Akurasi sitasi | 23/23 |
| Setia pada sumber menurut juri | 22/23 |
| Setia pada sumber, tinjauan manual | 23/23 |
| Median latensi agent | 2,1 detik |
| Juri pada contoh uji | cocok 6/7 |

Satu kegagalan otomatis adalah salah nilai juri (menolak frasa "di Fawaz Fly").

Cari penerbangan, info dan rekomendasi kursi, peta kursi interaktif, tahan kursi 10 menit,
pembayaran **simulasi**, dan kode booking. Mendukung SQLite (lokal) dan PostgreSQL (Neon).

Aturan booking:

- Satu sesi punya satu tahanan, maksimal 4 kursi. Tahanan baru mengganti yang lama.
- Anti double booking dijamin `PRIMARY KEY (flight_id, seat)` dalam satu transaksi.
- Pembayaran hanya lewat tombol. Agent tidak punya tool bayar.
- Nama penumpang diisi di formulir dan tidak dikirim ke model.
- Kursi pintu darurat tidak bisa ditahan agent dan butuh persetujuan saat bayar.
- Booking milik akun penumpang (booking lama yang dibuat browser sebelum login dipindahkan ke
  akun). Sesi lain bisa membukanya di `/booking` dengan kode dan nama belakang (maksimal 10
  percobaan per sesi dan 200 total per jam).
- Ganti kursi: diusulkan agent atau formulir, diterapkan hanya lewat tombol konfirmasi, sampai
  1 jam sebelum berangkat. Selisih lebih mahal "dibayar" (simulasi), lebih murah hangus.
- Pembatalan hanya diajukan; keputusan oleh admin.

## Aturan maskapai (RAG dengan sitasi)

- Dokumen fiktif di `api/policies/*.md`, dipotong per judul `## Judul {#id}`.
- Pencarian hybrid: kata kunci (BM25) dan embedding `gemini-embedding-2` (768 dimensi), digabung
  dengan reciprocal rank fusion. Vektor disimpan sebagai JSON di database dan kemiripan dihitung
  di Python: korpus 17 potongan belum membutuhkan pgvector.
- Jika embedding gagal, pencarian memakai kata kunci saja.
- Server hanya menerima sitasi yang benar-benar diambil pada permintaan itu; sitasi karangan dibuang.

### Evals

```powershell
cd "$HOME\Documents\fawaz-fly"; .\api\.venv\Scripts\python evals\run.py retrieval
```

```powershell
.\api\.venv\Scripts\python evals\run.py retrieval --gemini
```

```powershell
.\api\.venv\Scripts\python evals\run.py answers
```

Evals booking dan keamanan (25 skenario, memakai Gemini asli; `--only ID` untuk satu skenario):

```powershell
.\api\.venv\Scripts\python evals\run.py booking
```

`answers` menjalankan 22 pertanyaan ke Gemini asli (sekitar 3-4 request per pertanyaan). Jawaban
lulus jika kata wajib ada, sitasinya sesuai, dan **juri kesetiaan** (LLM) tidak menemukan klaim di
luar sumber. Juri diuji dengan contoh yang sudah diketahui jawabannya:
`.\api\.venv\Scripts\python evals\run.py judge-check`.

Hasil pencarian pada 2 Desember 2026 (19 pertanyaan yang punya sumber):

| Mode | Recall@3 | Top-1 |
|---|---|---|
| Kata kunci | 18/19 | 18/19 |
| Hybrid | 19/19 | 19/19 |

Hasil jawaban agent (`gemini-3.5-flash-lite`, 22 pertanyaan, 2 Desember 2026):

| Ukuran | Awal | Dengan juri | Setelah perbaikan |
|---|---|---|---|
| Lulus otomatis | 22/22 (tanpa juri) | 19/22 | 21/22 |
| Akurasi sitasi | 22/22 | 21/22 | 22/22 |
| Setia pada sumber menurut juri | tidak diukur | 20/22 | 21/22 |
| Setia pada sumber, tinjauan manual | 21/22 | tidak ditinjau semua | 22/22 |
| Median latensi agent | 2,1 detik | 2,1 detik | 2,1 detik |

Yang diperbaiki:

- Agent menambah saran "dimasukkan ke bagasi tercatat" yang tidak ada di dokumen. Instruksi
  diperketat dua kali; setelah itu 3 dari 3 pengulangan bersih.
- Model sekali menulis `check-in#dokumen`, sehingga sitasi mentah tampil ke pengguna. Server kini
  mencocokkan penulisan itu.

Batas juri (`gemini-3.5-flash-lite`, model yang sama dengan agent): cocok 6/7 pada contoh uji. Ia
masih menganggap permintaan kode booking sebagai klaim, dan pada pengukuran terakhir menolak satu
jawaban yang kalimatnya tertulis di sumber. Kesalahannya sejauh ini ke arah terlalu ketat.

Angka ini optimistis: pertanyaan dibuat oleh penulis dokumen, instruksi diperbaiki berdasarkan
pertanyaan yang sama, dan tiap pengukuran penuh hanya satu kali.

## Admin (terminal)

```powershell
cd "$HOME\Documents\fawaz-fly\api"; .\.venv\Scripts\python admin.py
```

```powershell
.\.venv\Scripts\python admin.py setujui KODE
```

```powershell
.\.venv\Scripts\python admin.py tolak KODE
```

Untuk data produksi, set `$env:DATABASE_URL` ke koneksi Neon lebih dulu (atau isi di `api/.env`).

## Arsitektur

```mermaid
flowchart LR
    U([Penumpang / tamu]) --> W[web/ Next.js<br/>chat, peta kursi, panel booking]
    P([Staf / admin]) --> AD[web/ /admin<br/>dashboard petugas]
    W --> API[api/ FastAPI]
    AD --> API
    API --> AG[agent.py<br/>agent loop + system prompt]
    AG <--> G[(Gemini<br/>3.5 flash lite)]
    AG --> T[tools.py<br/>14 tools, hak akses dicek]
    T --> BK[bookings / aftersales<br/>checkin / delays]
    T --> R[retrieval.py<br/>BM25 + embedding + RRF]
    R --> PO[policies/*.md]
    BK --> DB[(SQLite lokal /<br/>PostgreSQL Neon)]
    API --> DB
    CLI[admin.py / users.py] --> DB
```

Agent hanya membaca dan mengusulkan. Semua yang mengubah uang atau status final (bayar,
konfirmasi usulan, check-in, setujui pembatalan, delay) hanya lewat tombol atau petugas, dan dicek
di server.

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

### macOS atau Linux

Sama seperti di atas, dengan path venv `.venv/bin/python`:

```bash
cd api && python3 -m venv .venv && .venv/bin/python -m pip install -r requirements.txt
```

```bash
cp .env.example .env
```

```bash
.venv/bin/python -m uvicorn main:app --env-file .env --port 8000
```

Tes dan evals: `.venv/bin/python -m unittest -v` (di `api/`) dan
`api/.venv/bin/python evals/run.py booking` (di akar repository).

## Tes backend (tanpa API key)

```powershell
cd "$HOME\Documents\fawaz-fly\api"; .\.venv\Scripts\python -m unittest -v
```

108 tes; 3 tes PostgreSQL dilewati jika `FLY_TEST_DATABASE_URL` kosong. Model diganti klien palsu,
jadi tes tidak memakai kuota Gemini.

## Log

Setiap permintaan API mendapat request ID (dari `x-vercel-id` atau `x-request-id`, atau dibuat
acak). ID ini dikirim balik di header `X-Request-ID` dan di isi respons error 500, jadi keluhan
pengguna bisa dicocokkan dengan log.

- Satu baris per permintaan: method, path, status, durasi, pengguna (`#` + 6 karakter ID dan
  peran), dan IP.
- Langkah agent: durasi tiap panggilan Gemini, tool yang dipanggil beserta argumen dan ringkasan
  hasil. Email disamarkan (`uj***@domain`); nama penumpang dan password tidak dicatat.
- Error HTTP dan validasi (422) dicatat beserta alasannya.
- Tingkat log diatur lewat `LOG_LEVEL` di `api/.env` (misalnya `DEBUG`); saat unittest, default
  `CRITICAL` agar keluaran tes bersih.

## Tes dengan PostgreSQL asli (opsional)

Pakai koneksi **unpooled** dari Neon (bukan yang berakhiran `-pooler`). Tes bekerja di schema
sementara dan menghapusnya, termasuk tes 24 permintaan serentak.

```powershell
cd "$HOME\Documents\fawaz-fly\api"
```

```powershell
$env:FLY_TEST_DATABASE_URL = "tempel-koneksi-unpooled"
```

```powershell
.\.venv\Scripts\python -m unittest test_postgres -v
```

## Deploy ke Vercel (dua project dari satu repository)

Backend dan frontend adalah dua project Vercel. Urutannya penting karena frontend butuh alamat backend.

**1. Database Neon.** Di Vercel buka Storage, tambahkan Neon (paket Free). Auth dan fitur tambahan
dimatikan. Saat menghubungkan ke project, isi Custom Prefix `DATABASE` agar variabelnya bernama
`DATABASE_URL`.

**2. Backend.** Import repository, set **Root Directory** `api`, lalu isi variabel
`GEMINI_API_KEY`, `GMAIL_USER`, `GMAIL_APP_PASSWORD`, dan `APP_URL` (alamat produksi frontend,
tanpa garis miring di akhir; dipakai untuk link verifikasi email). App Password dibuat di akun
Google: Keamanan, Verifikasi 2 Langkah, App passwords. Hubungkan database Neon ke project ini. Entry point sudah diatur di
`api/pyproject.toml` (`main:app`). Setelah deploy, `GET /api/health` harus membalas `{"ok": true}`.

**3. Frontend.** Import repository yang sama sebagai project kedua, set **Root Directory** `web`,
dan isi variabel `API_URL` dengan alamat produksi backend (tanpa garis miring di akhir). Deploy.

**4. Isi jadwal (opsional).** Permintaan pertama membuat jadwal 14 hari dan terasa lambat. Untuk
mengisinya lebih dulu dari komputer Anda:

```powershell
cd "$HOME\Documents\fawaz-fly\api"; $env:DATABASE_URL = "koneksi-neon"; .\.venv\Scripts\python seed.py
```

Catatan:

- Bagikan alamat produksi frontend. Alamat khusus per-deployment dilindungi login Vercel.
- `DATABASE_URL` dipakai di Vercel dan di komputer lokal (`api/.env`); jika kosong, dipakai SQLite.
- Tabel `usage_log` dan `chat_sessions` belum dibersihkan otomatis.
- Paket Hobby Vercel ditujukan untuk pemakaian non-komersial.

## Struktur

| File | Isi |
|---|---|
| `api/seats.py` | Tata letak, harga, rekomendasi kursi |
| `api/schedule.py` | Jadwal simulasi 14 hari |
| `api/tools.py` | Tools agent |
| `api/bookings.py` | Tahan kursi, pembayaran simulasi, kode booking |
| `api/aftersales.py` | Cek booking, ganti kursi, pembatalan |
| `api/admin.py` | Alat admin terminal |
| `api/mailer.py` | Email verifikasi lewat Gmail SMTP |
| `api/retrieval.py` | Pencarian aturan dan sitasi |
| `api/checkin.py` | Check-in, boarding pass, bagasi, makanan |
| `api/policies/` | Dokumen aturan maskapai |
| `evals/` | Kasus uji dan skor |
| `evals/booking_evals.py` | Skenario booking dan keamanan, invarian, penilai |
| `api/agent.py` | Agent loop dan system prompt |
| `api/chat.py` | Sesi, riwayat, batas pemakaian |
| `api/main.py` | Endpoint FastAPI |
| `api/db.py` | Koneksi SQLite atau PostgreSQL dan skema |
| `api/seed.py` | Mengisi jadwal ke database |
| `api/auth.py`, `api/users.py` | Akun, sesi, batas gagal login, skrip akun terminal |
| `api/ops.py` | Data panel petugas dan log audit |
| `api/delays.py` | Delay dan jadwal ulang |
| `api/logs.py` | Request ID dan format log |
| `web/app/page.tsx` | Halaman chat |
| `web/app/admin/[[...section]]/page.tsx` | Panel petugas, satu URL per menu |
| `web/components/` | Kartu penerbangan, peta kursi, panel booking, formulir |
| `web/components/ops/` | Menu panel petugas |
| `web/components/FormErrors.tsx` | Validasi formulir saat tombol diklik |
| `web/lib/url-state.ts` | Filter, pencarian, urutan, dan rentang tanggal di URL |

## Batasan

- Satu worker, pesan diproses bergantian.
- Kursi terisi dibuat acak (simulasi).
- Free tier Gemini: isi chat dapat dipakai Google dan ditinjau manusia. Pakai data dummy.
