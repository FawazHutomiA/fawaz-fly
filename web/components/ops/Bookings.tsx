"use client";

import { BUTTON, CARD, type OpsBooking } from "@/lib/ops";
import { rupiah } from "@/lib/types";

export default function Bookings({
  bookings,
  canDecide,
  busy,
  onDecide,
}: {
  bookings: OpsBooking[];
  canDecide: boolean;
  busy: boolean;
  onDecide: (code: string, approve: boolean) => void;
}) {
  if (!bookings.length) return <p className="text-sm text-slate-500">Tidak ada data.</p>;
  return (
    <ul className="flex flex-col gap-2">
      {bookings.map((b) => (
        <li key={b.code + b.flight_id + b.seats.join()} className={CARD}>
          <p className="font-semibold">
            <span className="font-mono">{b.code}</span> · {b.flight_id} · {b.seats.join(", ")}
          </p>
          <p className="text-sm text-slate-500">
            {b.status}
            {b.checked_in ? " · sudah check-in" : ""} · {rupiah(b.total)} · akun {b.owner ?? "-"}
          </p>
          {b.passengers.length > 0 && <p className="text-sm">{b.passengers.join(", ")}</p>}
          {b.cancel_request && (
            <p className="text-sm text-amber-600">
              Pembatalan: {b.cancel_request.status} · {b.cancel_request.reason}
            </p>
          )}
          {canDecide && b.cancel_request?.status === "open" && (
            <div className="mt-2 flex gap-2">
              <button type="button" disabled={busy} onClick={() => onDecide(b.code, true)} className={BUTTON}>
                Setujui batal
              </button>
              <button type="button" disabled={busy} onClick={() => onDecide(b.code, false)} className={BUTTON}>
                Tolak
              </button>
            </div>
          )}
        </li>
      ))}
    </ul>
  );
}
