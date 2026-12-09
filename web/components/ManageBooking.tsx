"use client";

import { FormEvent, useState } from "react";
import { CheckIn, ExtrasForm, ExtrasSummary } from "@/components/CheckInExtras";
import Reschedule from "@/components/Reschedule";
import { api } from "@/lib/api";
import { rupiah, type Booking } from "@/lib/types";

const FIELD =
  "rounded-lg border border-slate-200 bg-slate-50 px-2 py-1 text-sm";
const BUTTON = "rounded-full border border-slate-200 bg-white px-4 py-1.5 text-sm font-medium disabled:opacity-50";

/** Booking lunas: ringkasan, ganti kursi (usul lalu konfirmasi), dan pengajuan pembatalan. */
export default function ManageBooking({ booking, onChange }: { booking: Booking; onChange: () => void }) {
  const [oldSeat, setOldSeat] = useState("");
  const [newSeat, setNewSeat] = useState("");
  const [reason, setReason] = useState("");
  const [accepted, setAccepted] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const base = `/api/bookings/${booking.code}`;
  const current = booking.seats.includes(oldSeat) ? oldSeat : booking.seats[0];
  const change = booking.pending_change;
  const request = booking.cancel_request;
  const cancelled = booking.status === "cancelled";

  async function act(path: string, method: string, body?: unknown) {
    setBusy(true);
    setError("");
    try {
      await api(path, method, body);
      setAccepted(false);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
      onChange();
    }
  }

  function propose(event: FormEvent) {
    event.preventDefault();
    act(`${base}/seat-change`, "POST", { old_seat: current, new_seat: newSeat });
  }

  function cancel(event: FormEvent) {
    event.preventDefault();
    act(`${base}/cancel-request`, "POST", { reason });
  }

  return (
    <section
      className={`flex flex-col gap-2 rounded-2xl border-2 shadow-lg shadow-indigo-100 bg-white p-3 ${
        cancelled ? "border-red-600" : "border-emerald-600"
      }`}
    >
      <p className="font-semibold">
        {cancelled ? "❌ Dibatalkan · " : "✅ "}Kode booking{" "}
        <span className="font-mono tracking-widest">{booking.code}</span>
      </p>
      <p className="text-sm">
        {booking.flight_code} {booking.origin} → {booking.destination} · {booking.date}{" "}
        {booking.departs}
      </p>
      <p className="text-sm">
        {booking.seats.map((s) => `${s} ${booking.passengers[s]}`).join(", ")} ·{" "}
        {rupiah(booking.total)} (pembayaran simulasi)
      </p>

      {!cancelled && <Reschedule booking={booking} busy={busy} act={act} />}
      <ExtrasSummary booking={booking} />
      {!cancelled && request?.status !== "open" && <CheckIn booking={booking} busy={busy} act={act} />}

      {request?.status === "open" && (
        <p className="text-sm text-amber-600">Pengajuan pembatalan menunggu keputusan admin.</p>
      )}
      {request?.status === "rejected" && <p className="text-sm">Pengajuan pembatalan ditolak admin.</p>}

      {!cancelled && request?.status !== "open" && (
        <details open={change !== null || booking.pending_extras !== null || undefined}>
          <summary className="cursor-pointer text-sm">Kelola booking</summary>
          <div className="mt-2 flex flex-col gap-3">
            <ExtrasForm booking={booking} busy={busy} act={act} />
            {booking.checked_in ? (
              <p className="text-sm text-slate-500">Kursi tidak bisa diganti setelah check-in.</p>
            ) : change ? (
              <div className="flex flex-col gap-2 text-sm">
                <p>
                  Ganti kursi {change.old_seat} → <b>{change.new_seat}</b>. Biaya tambahan{" "}
                  {rupiah(change.extra)} (simulasi). Selisih lebih murah tidak dikembalikan.
                </p>
                {change.exit_row && (
                  <label className="flex gap-2">
                    <input type="checkbox" checked={accepted} onChange={(e) => setAccepted(e.target.checked)} />
                    Penumpang dewasa, sehat, dan bersedia membantu saat evakuasi.
                  </label>
                )}
                <div className="flex gap-2">
                  <button
                    type="button"
                    disabled={busy || (change.exit_row && !accepted)}
                    onClick={() => act(`${base}/seat-change/confirm`, "POST", { accept_exit_row: accepted })}
                    className="rounded-full bg-emerald-700 px-3 py-1.5 text-white disabled:opacity-50"
                  >
                    Konfirmasi ganti kursi
                  </button>
                  <button type="button" disabled={busy} onClick={() => act(`${base}/seat-change`, "DELETE")} className={BUTTON}>
                    Batal
                  </button>
                </div>
              </div>
            ) : (
              <form onSubmit={propose} className="flex flex-wrap items-center gap-2 text-sm">
                <label className="flex items-center gap-1">
                  Ganti
                  <select value={current} onChange={(e) => setOldSeat(e.target.value)} className={FIELD}>
                    {booking.seats.map((s) => (
                      <option key={s} value={s}>
                        {s}
                      </option>
                    ))}
                  </select>
                </label>
                <label className="flex items-center gap-1">
                  menjadi
                  <input
                    required
                    maxLength={3}
                    placeholder="15C"
                    value={newSeat}
                    onChange={(e) => setNewSeat(e.target.value)}
                    className={`${FIELD} w-20 uppercase`}
                  />
                </label>
                <button disabled={busy} className={BUTTON}>
                  Cek biaya
                </button>
              </form>
            )}
            <form onSubmit={cancel} className="flex gap-2">
              <input
                required
                minLength={3}
                maxLength={300}
                aria-label="Alasan pembatalan"
                placeholder="Alasan pembatalan"
                value={reason}
                onChange={(e) => setReason(e.target.value)}
                className={`${FIELD} min-w-0 flex-1`}
              />
              <button disabled={busy} className={BUTTON}>
                Ajukan batal
              </button>
            </form>
          </div>
        </details>
      )}
      {error && (
        <p role="alert" className="text-sm text-red-600">
          {error}
        </p>
      )}
    </section>
  );
}
