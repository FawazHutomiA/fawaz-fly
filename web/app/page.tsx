"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { AccountButton, useAuth } from "@/components/Auth";
import BookingPanel from "@/components/BookingPanel";
import FlightList from "@/components/FlightList";
import SeatMap from "@/components/SeatMap";
import { api } from "@/lib/api";
import type { Booking, ChatMessage, Source, TraceItem } from "@/lib/types";

const EXAMPLES = [
  "Besok ada penerbangan Jakarta ke Bali?",
  "Penerbangan termurah ke Surabaya lusa",
  "Berapa jatah bagasi kelas ekonomi?",
];

export default function Home() {
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [bookings, setBookings] = useState<Booking[]>([]);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [seatFlight, setSeatFlight] = useState<string | null>(null);
  const end = useRef<HTMLDivElement>(null);
  const { user } = useAuth();
  const isPassenger = user?.role === "passenger";

  const refreshBookings = useCallback(() => {
    if (!isPassenger) {
      setBookings([]);
      return;
    }
    api<{ bookings: Booking[] }>("/api/bookings")
      .then((data) => setBookings(data.bookings))
      .catch(() => {}); // chat tetap bisa dipakai; dicoba lagi pada aksi berikutnya
  }, [isPassenger]);

  useEffect(refreshBookings, [refreshBookings]);

  useEffect(() => {
    end.current?.scrollIntoView({ block: "end" });
  }, [messages, busy]);

  async function send(text: string) {
    if (!text.trim() || busy) return;
    setMessages((m) => [...m, { from: "user", text }]);
    setInput("");
    setBusy(true);
    try {
      const data = await api<{ reply: string; trace: TraceItem[]; sources?: Source[] }>(
        "/api/chat",
        "POST",
        { message: text },
      );
      setMessages((m) => [
        ...m,
        { from: "bot", text: data.reply, trace: data.trace, sources: data.sources },
      ]);
    } catch (error) {
      setMessages((m) => [...m, { from: "bot", text: "Gagal: " + (error as Error).message }]);
    } finally {
      setBusy(false);
      refreshBookings(); // agent mungkin menahan atau melepas kursi
    }
  }

  async function reset() {
    try {
      await api("/api/reset", "POST");
      setMessages([]);
    } catch (error) {
      setMessages((m) => [...m, { from: "bot", text: "Gagal: " + (error as Error).message }]);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    send(input);
  }

  return (
    <main className="mx-auto flex h-dvh max-w-2xl flex-col gap-3 p-4">
      <header className="flex items-center justify-between gap-3">
        <h1 className="text-xl font-bold">✈️ Fawaz Fly</h1>
        <div className="flex gap-2">
          <Link href="/booking" className="rounded-lg border px-3 py-1 text-sm">
            Cek booking
          </Link>
          <button type="button" onClick={reset} disabled={busy} className="rounded-lg border px-3 py-1 text-sm">
            Chat baru
          </button>
          <AccountButton onLogout={() => setMessages([])} />
        </div>
      </header>
      <p className="text-sm text-slate-500">
        Demo portofolio: maskapai, jadwal, harga, dan pembayaran fiktif. Gunakan nama dummy; isi chat
        diproses Gemini API. Untuk usia 18 tahun ke atas. Cari dan tanya tanpa akun; memesan perlu
        masuk.{" "}
        <Link href="/admin" className="underline">
          Dashboard petugas
        </Link>
      </p>

      <div className="flex flex-1 flex-col gap-3 overflow-y-auto" aria-live="polite">
        {messages.length === 0 &&
          EXAMPLES.map((example) => (
            <button
              key={example}
              type="button"
              onClick={() => send(example)}
              className="self-start rounded-full border px-3 py-1.5 text-sm"
            >
              {example}
            </button>
          ))}
        {messages.map((m, i) => (
          <div key={i} className="flex flex-col gap-2">
            {m.trace && <Cards trace={m.trace} onShowSeats={setSeatFlight} />}
            <p
              className={
                "max-w-[85%] whitespace-pre-wrap break-words rounded-2xl px-4 py-2 " +
                (m.from === "user"
                  ? "self-end bg-sky-700 text-white"
                  : "self-start bg-white shadow-sm dark:bg-slate-900")
              }
            >
              {m.text}
            </p>
            {m.sources?.map((s) => (
              <details key={s.source_id} className="max-w-[85%] text-xs text-slate-500">
                <summary className="cursor-pointer">
                  [{s.number}] Sumber: {s.title}
                </summary>
                <p className="mt-1 border-l-2 border-sky-700 pl-2">{s.text}</p>
              </details>
            ))}
          </div>
        ))}
        {busy && <p className="text-sm text-slate-500">Mengetik…</p>}
        <div ref={end} />
      </div>

      {bookings.length > 0 && (
        <div className="flex max-h-[45dvh] shrink-0 flex-col gap-2 overflow-y-auto">
          {bookings.map((b) => (
            <BookingPanel key={b.code} booking={b} onChange={refreshBookings} />
          ))}
        </div>
      )}

      <form onSubmit={submit} className="flex gap-2">
        <input
          value={input}
          onChange={(e) => setInput(e.target.value)}
          maxLength={500}
          aria-label="Pesan"
          placeholder="Tanya jadwal, kursi, atau booking…"
          className="min-w-0 flex-1 rounded-xl border border-slate-300 bg-white px-3 py-2 dark:border-slate-700 dark:bg-slate-900"
        />
        <button disabled={busy} className="rounded-xl bg-sky-700 px-4 py-2 text-white disabled:opacity-50">
          Kirim
        </button>
      </form>

      {seatFlight && (
        <SeatMap
          key={seatFlight}
          flightId={seatFlight}
          onClose={() => setSeatFlight(null)}
          onHeld={refreshBookings}
        />
      )}
    </main>
  );
}

/** Kartu penerbangan dan tombol peta kursi, diambil dari hasil tool (bukan dari teks model). */
function Cards({ trace, onShowSeats }: { trace: TraceItem[]; onShowSeats: (id: string) => void }) {
  const { user, openLogin } = useAuth();
  const needsLogin = !user && trace.some((t) => t.result.login_required);
  const flights = trace.flatMap((t) => t.result.flights ?? []);
  const seatIds = [...new Set(trace.flatMap((t) => (t.result.flight_id ? [t.result.flight_id] : [])))];

  return (
    <>
      {needsLogin && (
        <button
          type="button"
          onClick={openLogin}
          className="self-start rounded-lg bg-sky-700 px-3 py-1.5 text-sm text-white"
        >
          Masuk atau daftar untuk melanjutkan
        </button>
      )}
      {flights.length > 0 && <FlightList flights={flights} onShowSeats={onShowSeats} />}
      {seatIds.map((id) => (
        <button
          key={id}
          type="button"
          onClick={() => onShowSeats(id)}
          className="self-start rounded-lg border px-3 py-1.5 text-sm"
        >
          Buka peta kursi {id}
        </button>
      ))}
      {trace.length > 0 && (
        <details className="text-xs text-slate-500">
          <summary>Tool dipakai: {trace.map((t) => t.tool).join(", ")}</summary>
          <pre className="whitespace-pre-wrap break-all">{JSON.stringify(trace, null, 2)}</pre>
        </details>
      )}
    </>
  );
}
