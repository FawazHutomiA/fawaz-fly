"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";
import { MEALS, mealName, rupiah, type Booking } from "@/lib/types";

const FIELD =
  "rounded-lg border border-slate-200 bg-slate-50 px-2 py-1 text-sm";
const BUTTON = "rounded-full border border-slate-200 bg-white px-4 py-1.5 text-sm font-medium disabled:opacity-50";
const PRIMARY = "rounded-full bg-emerald-700 px-3 py-1.5 text-sm text-white disabled:opacity-50";

type Act = (path: string, method: string, body?: unknown) => void;

export function CheckIn({ booking, busy, act }: { booking: Booking; busy: boolean; act: Act }) {
  const [declared, setDeclared] = useState(false);

  if (booking.checked_in) {
    return (
      <Link href={`/boarding-pass/${booking.code}`} className={`${PRIMARY} self-start`}>
        Lihat boarding pass
      </Link>
    );
  }
  if (!booking.checkin.open) {
    return (
      <p className="text-sm text-slate-500">
        Check-in online: {booking.checkin.opens_at} sampai {booking.checkin.closes_at} (waktu
        setempat).
      </p>
    );
  }
  return (
    <div className="flex flex-col gap-2 text-sm">
      <label className="flex gap-2">
        <input type="checkbox" checked={declared} onChange={(e) => setDeclared(e.target.checked)} />
        Penumpang tidak membawa barang terlarang, dan power bank hanya dibawa di kabin.
      </label>
      <button
        type="button"
        disabled={busy || !declared}
        onClick={() => act(`/api/bookings/${booking.code}/check-in`, "POST", { declare_safe: true })}
        className={`${PRIMARY} self-start`}
      >
        Check-in sekarang
      </button>
    </div>
  );
}

export function ExtrasSummary({ booking }: { booking: Booking }) {
  const items = Object.entries(booking.extras).map(([seat, e]) =>
    [seat, e.baggage_kg ? `+${e.baggage_kg} kg` : "", e.meal ? mealName(e.meal) : ""]
      .filter(Boolean)
      .join(" "),
  );
  return items.length ? <p className="text-sm">Tambahan: {items.join(" · ")}</p> : null;
}

export function ExtrasForm({ booking, busy, act }: { booking: Booking; busy: boolean; act: Act }) {
  const [seat, setSeat] = useState("");
  const [kg, setKg] = useState("0");
  const [meal, setMeal] = useState("");
  const base = `/api/bookings/${booking.code}/extras`;
  const current = booking.seats.includes(seat) ? seat : booking.seats[0];
  const pending = booking.pending_extras;

  if (pending) {
    return (
      <div className="flex flex-col gap-2 text-sm">
        <p>
          Tambahan untuk {pending.seat}:{" "}
          {[pending.baggage_kg ? `bagasi ${pending.baggage_kg} kg` : "", pending.meal ? mealName(pending.meal) : ""]
            .filter(Boolean)
            .join(" dan ")}
          . Total <b>{rupiah(pending.price)}</b>.
        </p>
        <div className="flex gap-2">
          <button type="button" disabled={busy} onClick={() => act(`${base}/confirm`, "POST")} className={PRIMARY}>
            Bayar (simulasi)
          </button>
          <button type="button" disabled={busy} onClick={() => act(base, "DELETE")} className={BUTTON}>
            Batal
          </button>
        </div>
      </div>
    );
  }

  function propose(event: FormEvent) {
    event.preventDefault();
    act(base, "POST", { seat: current, baggage_kg: Number(kg), meal });
  }

  return (
    <form onSubmit={propose} className="flex flex-wrap items-center gap-2 text-sm">
      <select aria-label="Penumpang" value={current} onChange={(e) => setSeat(e.target.value)} className={FIELD}>
        {booking.seats.map((s) => (
          <option key={s} value={s}>
            {s} {booking.passengers[s]}
          </option>
        ))}
      </select>
      <select aria-label="Bagasi tambahan" value={kg} onChange={(e) => setKg(e.target.value)} className={FIELD}>
        {[0, 5, 10, 15, 20].map((n) => (
          <option key={n} value={n}>
            {n ? `+${n} kg (${rupiah(n * 40000)})` : "Tanpa bagasi"}
          </option>
        ))}
      </select>
      <select aria-label="Makanan" value={meal} onChange={(e) => setMeal(e.target.value)} className={FIELD}>
        <option value="">Tanpa makanan</option>
        {Object.entries(MEALS).map(([id, label]) => (
          <option key={id} value={id}>
            {label}
          </option>
        ))}
      </select>
      <button disabled={busy || (kg === "0" && !meal)} className={BUTTON}>
        Cek harga
      </button>
    </form>
  );
}
