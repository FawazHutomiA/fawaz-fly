"use client";

import { FormEvent, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { rupiah, type Booking } from "@/lib/types";

/** Satu booking: formulir bayar untuk tahanan, atau ringkasan untuk yang sudah dibayar. */
export default function BookingPanel({ booking, onChange }: { booking: Booking; onChange: () => void }) {
  const [names, setNames] = useState<Record<string, string>>({});
  const [accepted, setAccepted] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const route = `${booking.flight_code} ${booking.origin} → ${booking.destination} · ${booking.date} ${booking.departs}`;

  async function act(action: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
      onChange();
    }
  }

  function pay(event: FormEvent) {
    event.preventDefault();
    act(() =>
      api(`/api/bookings/${booking.code}/pay`, "POST", { names, accept_exit_row: accepted }),
    );
  }

  if (booking.status === "paid") {
    return (
      <section className="rounded-xl border-2 border-emerald-600 bg-white p-3 dark:bg-slate-900">
        <p className="font-semibold">
          ✅ Kode booking <span className="font-mono tracking-widest">{booking.code}</span>
        </p>
        <p className="text-sm">{route}</p>
        <p className="text-sm">
          {booking.seats.map((s) => `${s} ${booking.passengers[s]}`).join(", ")} ·{" "}
          {rupiah(booking.total)} (pembayaran simulasi)
        </p>
      </section>
    );
  }

  return (
    <form
      onSubmit={pay}
      className="flex flex-col gap-2 rounded-xl border-2 border-amber-500 bg-white p-3 dark:bg-slate-900"
    >
      <div className="flex justify-between gap-2">
        <p className="font-semibold">Kursi ditahan: {booking.seats.join(", ")}</p>
        <Countdown until={booking.hold_expires} onDone={onChange} />
      </div>
      <p className="text-sm">{route}</p>
      {booking.seats.map((seat) => (
        <label key={seat} className="flex items-center gap-2 text-sm">
          <span className="w-10 font-mono">{seat}</span>
          <input
            required
            minLength={2}
            maxLength={40}
            autoComplete="off"
            placeholder="Nama dummy penumpang"
            value={names[seat] ?? ""}
            onChange={(e) => setNames({ ...names, [seat]: e.target.value })}
            className="min-w-0 flex-1 rounded-lg border border-slate-300 bg-transparent px-2 py-1 dark:border-slate-700"
          />
        </label>
      ))}
      {booking.exit_row_seats.length > 0 && (
        <label className="flex gap-2 text-sm">
          <input type="checkbox" required checked={accepted} onChange={(e) => setAccepted(e.target.checked)} />
          Penumpang di {booking.exit_row_seats.join(", ")} berusia dewasa, sehat, dan bersedia
          membantu saat evakuasi.
        </label>
      )}
      {error && (
        <p role="alert" className="text-sm text-red-600">
          {error}
        </p>
      )}
      <div className="flex gap-2">
        <button disabled={busy} className="rounded-lg bg-emerald-700 px-3 py-1.5 text-sm text-white disabled:opacity-50">
          Bayar {rupiah(booking.total)} (simulasi)
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => act(() => api("/api/holds", "DELETE"))}
          className="rounded-lg border px-3 py-1.5 text-sm"
        >
          Lepaskan kursi
        </button>
      </div>
    </form>
  );
}

function Countdown({ until, onDone }: { until: string; onDone: () => void }) {
  const [left, setLeft] = useState<number | null>(null);

  useEffect(() => {
    let timer: ReturnType<typeof setInterval>;
    const tick = () => {
      const seconds = Math.max(0, Math.round((Date.parse(until) - Date.now()) / 1000));
      setLeft(seconds);
      if (seconds === 0) {
        clearInterval(timer);
        onDone();
      }
    };
    timer = setInterval(tick, 1000);
    tick();
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [until]);

  if (left === null) return null;
  const minutes = Math.floor(left / 60);
  const seconds = String(left % 60).padStart(2, "0");
  return <span className="font-mono">{`${minutes}:${seconds}`}</span>;
}
