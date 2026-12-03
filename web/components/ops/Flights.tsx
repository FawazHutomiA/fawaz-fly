"use client";

import { FormEvent, useState } from "react";
import { BUTTON, CARD, FIELD, type OpsFlight } from "@/lib/ops";

type OnDelay = (flightId: string, minutes: number, note: string) => void;

export default function Flights({
  flights,
  canManage,
  busy,
  onDelay,
}: {
  flights: OpsFlight[];
  canManage: boolean;
  busy: boolean;
  onDelay: OnDelay;
}) {
  return (
    <ul className="flex flex-col gap-2">
      {flights.map((f) => {
        const percent = Math.round((f.taken / f.capacity) * 100);
        return (
          <li key={f.flight_id} className={CARD}>
            <p className="font-semibold">
              {f.flight_id.split("-")[0]} · {f.origin} → {f.destination} · {f.date} {f.departs}
            </p>
            <p className="text-sm text-slate-500">
              {f.taken}/{f.capacity} kursi terisi ({percent}%), {f.booked} dari booking aplikasi
            </p>
            <div className="mt-1 h-2 rounded bg-slate-200 dark:bg-slate-700" aria-hidden>
              <div className="h-2 rounded bg-sky-600" style={{ width: `${percent}%` }} />
            </div>
            {f.delay && (
              <p className="mt-1 text-sm text-amber-600">
                ⏱️ Terlambat {f.delay.minutes} menit → {f.delay.new_departs}
                {f.delay.note && ` · ${f.delay.note}`}
              </p>
            )}
            {canManage && <DelayForm flight={f} busy={busy} onDelay={onDelay} />}
          </li>
        );
      })}
    </ul>
  );
}

function DelayForm({ flight, busy, onDelay }: { flight: OpsFlight; busy: boolean; onDelay: OnDelay }) {
  const [minutes, setMinutes] = useState(String(flight.delay?.minutes ?? ""));
  const [note, setNote] = useState(flight.delay?.note ?? "");

  function submit(event: FormEvent) {
    event.preventDefault();
    onDelay(flight.flight_id, Number(minutes), note);
  }

  return (
    <details className="mt-2">
      <summary className="cursor-pointer text-sm">Atur delay</summary>
      <form onSubmit={submit} className="mt-2 flex flex-wrap gap-2">
        <input
          required
          type="number"
          min={15}
          max={720}
          aria-label={`Menit delay ${flight.flight_id}`}
          placeholder="Menit"
          value={minutes}
          onChange={(e) => setMinutes(e.target.value)}
          className={`${FIELD} w-24`}
        />
        <input
          maxLength={200}
          aria-label={`Catatan delay ${flight.flight_id}`}
          placeholder="Catatan untuk penumpang"
          value={note}
          onChange={(e) => setNote(e.target.value)}
          className={`${FIELD} min-w-0 flex-1`}
        />
        <button disabled={busy} className={BUTTON}>
          Simpan delay
        </button>
        {flight.delay && (
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              setMinutes("");
              setNote("");
              onDelay(flight.flight_id, 0, "");
            }}
            className={BUTTON}
          >
            Hapus delay
          </button>
        )}
      </form>
    </details>
  );
}
