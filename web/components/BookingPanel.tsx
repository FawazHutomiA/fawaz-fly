"use client";

import { FormEvent, useEffect, useState } from "react";
import { FieldError, INVALID, useFieldErrors } from "@/components/FormErrors";
import ManageBooking from "@/components/ManageBooking";
import { api } from "@/lib/api";
import { rupiah, type Booking } from "@/lib/types";

/** Satu booking: formulir bayar untuk tahanan, atau ringkasan untuk yang sudah dibayar. */
export default function BookingPanel({ booking, onChange }: { booking: Booking; onChange: () => void }) {
  const [names, setNames] = useState<Record<string, string>>({});
  const [accepted, setAccepted] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const { errors, validate, clear } = useFieldErrors();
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
    setError("");
    if (!validate(event.currentTarget)) return;
    act(() =>
      api(`/api/bookings/${booking.code}/pay`, "POST", { names, accept_exit_row: accepted }),
    );
  }

  if (booking.status !== "held") {
    return <ManageBooking booking={booking} onChange={onChange} />;
  }

  return (
    <form
      onSubmit={pay}
      noValidate
      className="flex flex-col gap-2 rounded-2xl border-2 shadow-lg shadow-indigo-100 border-amber-500 bg-white p-3"
    >
      <div className="flex justify-between gap-2">
        <p className="font-semibold">Kursi ditahan: {booking.seats.join(", ")}</p>
        <Countdown until={booking.hold_expires} onDone={onChange} />
      </div>
      <p className="text-sm">{route}</p>
      {booking.seats.map((seat) => (
        <div key={seat} className="flex flex-col gap-1">
          <label className="flex items-center gap-2 text-sm">
            <span className="w-10 font-mono">{seat}</span>
            <input
              required
              name={`name-${seat}`}
              minLength={2}
              maxLength={40}
              autoComplete="off"
              data-label={`Nama penumpang ${seat}`}
              aria-invalid={!!errors[`name-${seat}`]}
              placeholder="Nama dummy penumpang"
              value={names[seat] ?? ""}
              onChange={(e) => {
                setNames({ ...names, [seat]: e.target.value });
                clear(`name-${seat}`);
              }}
              className={`min-w-0 flex-1 rounded-lg border border-slate-200 bg-slate-50 px-2 py-1 ${errors[`name-${seat}`] ? INVALID : ""}`}
            />
          </label>
          <FieldError message={errors[`name-${seat}`]} className="ml-12" />
        </div>
      ))}
      {booking.exit_row_seats.length > 0 && (
        <div className="flex flex-col gap-1">
          <label className="flex gap-2 text-sm">
            <input
              type="checkbox"
              required
              name="exit"
              data-message="Centang pernyataan kursi darurat dulu."
              checked={accepted}
              onChange={(e) => {
                setAccepted(e.target.checked);
                clear("exit");
              }}
            />
            Penumpang di {booking.exit_row_seats.join(", ")} berusia dewasa, sehat, dan bersedia
            membantu saat evakuasi.
          </label>
          <FieldError message={errors.exit} />
        </div>
      )}
      {error && (
        <p role="alert" className="text-sm text-red-600">
          {error}
        </p>
      )}
      <div className="flex gap-2">
        <button disabled={busy} className="rounded-full bg-emerald-700 px-3 py-1.5 text-sm text-white disabled:opacity-50">
          Bayar {rupiah(booking.total)} (simulasi)
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => act(() => api("/api/holds", "DELETE"))}
          className="rounded-full border border-slate-200 bg-white px-4 py-1.5 text-sm font-medium"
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
