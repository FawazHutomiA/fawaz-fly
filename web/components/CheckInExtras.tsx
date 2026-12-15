"use client";

import { FieldError, useFieldErrors } from "@/components/FormErrors";
import Select from "@/components/Select";
import Link from "next/link";
import { FormEvent, useState } from "react";
import { MEALS, mealName, rupiah, type Booking } from "@/lib/types";

const BUTTON = "rounded-full border border-slate-200 bg-white px-4 py-1.5 text-sm font-medium disabled:opacity-50";
const PRIMARY = "rounded-full bg-emerald-700 px-3 py-1.5 text-sm text-white disabled:opacity-50";

type Act = (path: string, method: string, body?: unknown) => void;

export function CheckIn({ booking, busy, act }: { booking: Booking; busy: boolean; act: Act }) {
  const [declared, setDeclared] = useState(false);
  const { errors, clear, show } = useFieldErrors();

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
        <input
          type="checkbox"
          checked={declared}
          onChange={(e) => {
            setDeclared(e.target.checked);
            clear("declare");
          }}
        />
        Penumpang tidak membawa barang terlarang, dan power bank hanya dibawa di kabin.
      </label>
      <FieldError message={errors.declare} />
      <button
        type="button"
        disabled={busy}
        onClick={() =>
          declared
            ? act(`/api/bookings/${booking.code}/check-in`, "POST", { declare_safe: true })
            : show("declare", "Centang pernyataan barang bawaan dulu.")
        }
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
  const { errors, reset, show } = useFieldErrors();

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
    if (kg === "0" && !meal) return show("extras", "Pilih bagasi tambahan atau makanan dulu.");
    act(base, "POST", { seat: current, baggage_kg: Number(kg), meal });
  }

  return (
    <form onSubmit={propose} noValidate className="flex flex-wrap items-center gap-2 text-sm">
      <Select label="Penumpang" value={current} onChange={setSeat}
        options={booking.seats.map((s) => ({ value: s, label: `${s} ${booking.passengers[s] ?? ""}`.trim() }))} />
      <Select label="Bagasi tambahan" value={kg} onChange={(v) => { setKg(v); reset(); }}
        options={[0, 5, 10, 15, 20].map((n) => ({
          value: String(n),
          label: n ? `+${n} kg` : "Tanpa bagasi",
          hint: n ? rupiah(n * 40000) : undefined,
        }))} />
      <Select label="Makanan" value={meal} onChange={(v) => { setMeal(v); reset(); }}
        options={[{ value: "", label: "Tanpa makanan" }, ...Object.entries(MEALS).map(([id, label]) => ({ value: id, label }))]} />
      <button disabled={busy} className={BUTTON}>
        Cek harga
      </button>
      <FieldError message={errors.extras} className="basis-full" />
    </form>
  );
}
