"use client";

import { useState } from "react";
import { api } from "@/lib/api";
import type { Booking, RescheduleOption } from "@/lib/types";

const BUTTON = "rounded-full border border-slate-200 bg-white px-4 py-1.5 text-sm font-medium disabled:opacity-50";
const MIN_DELAY = 60; // sama dengan server, yang tetap memeriksa ulang

type Act = (path: string, method: string, body?: unknown) => Promise<void>;

/** Info delay dan jadwal ulang. Pindah penerbangan hanya terjadi lewat tombol konfirmasi. */
export default function Reschedule({ booking, busy, act }: { booking: Booking; busy: boolean; act: Act }) {
  const [options, setOptions] = useState<RescheduleOption[] | null>(null);
  const [error, setError] = useState("");
  const { delay, pending_reschedule: pending } = booking;
  const base = `/api/bookings/${booking.code}`;

  if (!delay) return null;
  const eligible =
    booking.status === "paid" && delay.minutes >= MIN_DELAY && booking.cancel_request?.status !== "open";

  async function load() {
    setError("");
    try {
      setOptions((await api<{ options: RescheduleOption[] }>(`${base}/reschedule-options`)).options);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <div className="flex flex-col items-start gap-2 rounded-lg border border-amber-500 p-2 text-sm">
      <p>
        ⏱️ <b>Terlambat {delay.minutes} menit.</b> Perkiraan berangkat {delay.new_departs}.
        {delay.note && ` ${delay.note}`}
      </p>
      {eligible && pending && (
        <>
          <p>
            Pindah ke <b>{pending.flight_id.split("-")[0]}</b> {pending.date} {pending.departs}, kursi{" "}
            {booking.seats.join(", ")} → <b>{pending.seats.join(", ")}</b>. Tanpa biaya.
            {booking.checked_in && " Anda harus check-in ulang."}
          </p>
          <div className="flex gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={() => {
                setOptions(null);
                act(`${base}/reschedule/confirm`, "POST");
              }}
              className="rounded-full bg-emerald-700 px-3 py-1.5 text-white disabled:opacity-50"
            >
              Konfirmasi pindah jadwal
            </button>
            <button type="button" disabled={busy} onClick={() => act(`${base}/reschedule`, "DELETE")} className={BUTTON}>
              Batal
            </button>
          </div>
        </>
      )}
      {eligible && !pending && (
        <>
          <button type="button" disabled={busy} onClick={load} className={BUTTON}>
            Lihat jadwal pengganti (gratis)
          </button>
          {options?.length === 0 && <p>Belum ada penerbangan pengganti yang tersedia.</p>}
          {options?.map((o) => (
            <button
              key={o.flight_id}
              type="button"
              disabled={busy}
              onClick={() => act(`${base}/reschedule`, "POST", { flight_id: o.flight_id })}
              className={`${BUTTON} text-left`}
            >
              {o.flight_id.split("-")[0]} · {o.date} {o.departs} · kursi {o.seats.join(", ")}
            </button>
          ))}
        </>
      )}
      {error && (
        <p role="alert" className="text-red-600">
          {error}
        </p>
      )}
    </div>
  );
}
