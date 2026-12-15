"use client";

import Link from "next/link";
import { FormEvent, useCallback, useEffect, useRef, useState } from "react";
import { useAuth } from "@/components/Auth";
import SiteNav from "@/components/SiteNav";
import BookingPanel from "@/components/BookingPanel";
import FlightList from "@/components/FlightList";
import Markdown from "@/components/Markdown";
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
    <main className="mx-auto flex min-h-dvh max-w-5xl flex-col gap-6 px-4 pb-8">
      <SiteNav
        current="/"
        onLogout={() => setMessages([])}
        extra={
          <button
            type="button"
            onClick={reset}
            disabled={busy}
            className="rounded-full px-3 py-1.5 hover:bg-white disabled:opacity-50"
          >
            Chat baru
          </button>
        }
      />

      <section className="grid items-center gap-6 md:grid-cols-[1.1fr_1fr]">
        <div className="flex flex-col gap-4">
          <h1 className="text-5xl font-extrabold leading-[1.05] tracking-tight md:text-6xl">
            SIAP
            <br />
            TERBANG?
          </h1>
          <p className="max-w-md text-slate-500">
            Tanya jadwal, harga, kursi, dan aturan bagasi. Asisten AI Fawaz Fly mencarikan, Anda yang
            memutuskan.
          </p>
          <p className="max-w-md text-xs text-slate-500">
            Demo portofolio: maskapai, jadwal, harga, dan pembayaran fiktif. Gunakan nama dummy; isi
            chat diproses Gemini API. Untuk usia 18 tahun ke atas. Cari dan tanya tanpa akun; memesan
            perlu masuk.
          </p>
        </div>
        <HeroTicket />
      </section>

      <section className="flex flex-1 flex-col gap-3 rounded-3xl bg-white p-4 shadow-xl shadow-indigo-200/60 md:p-6">
        <div className="flex min-h-72 flex-1 flex-col gap-3 overflow-y-auto" aria-live="polite">
          {messages.length === 0 && (
            <>
              <p className="text-sm font-semibold text-slate-500">Coba tanyakan:</p>
              {EXAMPLES.map((example) => (
                <button
                  key={example}
                  type="button"
                  onClick={() => send(example)}
                  className="self-start rounded-full border border-slate-200 bg-slate-50 px-4 py-2 text-sm hover:border-sky-700"
                >
                  {example}
                </button>
              ))}
            </>
          )}
          {messages.map((m, i) => (
            <div key={i} className="flex flex-col gap-2">
              {m.trace && <Cards trace={m.trace} onShowSeats={setSeatFlight} />}
              <div
                className={
                  "max-w-[85%] break-words rounded-2xl px-4 py-2 " +
                  (m.from === "user"
                    ? "self-end whitespace-pre-wrap bg-sky-700 text-white shadow-lg shadow-indigo-300/40"
                    : "self-start bg-slate-100")
                }
              >
                {m.from === "user" ? m.text : <Markdown text={m.text} />}
              </div>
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

        <form onSubmit={submit} className="flex gap-2 rounded-2xl bg-slate-50 p-2 ring-1 ring-slate-200">
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            maxLength={500}
            aria-label="Pesan"
            placeholder="Tanya jadwal, kursi, atau booking…"
            className="min-w-0 flex-1 bg-transparent px-3 py-2 outline-none"
          />
          <button
            disabled={busy}
            className="rounded-xl bg-sky-700 px-6 py-2 font-semibold text-white shadow-lg shadow-indigo-300/50 disabled:opacity-50"
          >
            Kirim
          </button>
        </form>
      </section>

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

/** Ilustrasi hero: bola dunia bergradien dan kartu tiket dekoratif (bukan data nyata). */
function HeroTicket() {
  return (
    <div aria-hidden="true" className="relative mx-auto flex w-full max-w-md flex-col items-center">
      <div className="relative h-44 w-44">
        <div className="absolute inset-0 rounded-full bg-gradient-to-br from-cyan-400 via-indigo-500 to-fuchsia-500 shadow-2xl shadow-indigo-300" />
        <div className="absolute -inset-4 rotate-[-18deg] rounded-full border-4 border-pink-400/70" />
        <span className="absolute -top-6 left-6 rotate-[-25deg] text-7xl drop-shadow-lg">✈️</span>
      </div>
      <div className="ticket mt-6 w-full rounded-2xl bg-white p-4 shadow-xl shadow-indigo-200/70">
        <div className="flex items-center justify-between text-xs">
          <span className="rounded bg-sky-700 px-2 py-0.5 font-semibold text-white">Economy Saver</span>
          <span className="font-semibold">CGK → DPS</span>
        </div>
        <p className="mt-3 text-sm font-bold">Contoh tiket</p>
        <div className="mt-2 grid grid-cols-3 gap-2 text-[11px] text-slate-500">
          <span>Penumpang<b className="block text-navy">Sari Wijaya</b></span>
          <span>Penerbangan<b className="block text-navy">FF 105</b></span>
          <span>Kursi<b className="block text-navy">17B</b></span>
        </div>
        <div className="mt-3 h-8 rounded-sm bg-[repeating-linear-gradient(90deg,#0b1b4d_0_2px,transparent_2px_5px,#0b1b4d_5px_6px,transparent_6px_10px)]" />
      </div>
    </div>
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
          className="self-start rounded-full bg-sky-700 px-4 py-1.5 text-sm font-semibold text-white shadow-md shadow-indigo-300/50"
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
          className="self-start rounded-full border border-slate-200 bg-white px-4 py-1.5 text-sm font-medium"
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
