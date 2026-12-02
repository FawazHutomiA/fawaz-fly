"use client";

import Link from "next/link";
import { FormEvent, useState } from "react";
import BookingPanel from "@/components/BookingPanel";
import { api } from "@/lib/api";
import type { Booking } from "@/lib/types";

const FIELD = "rounded-xl border border-slate-300 bg-white px-3 py-2 dark:border-slate-700 dark:bg-slate-900";

export default function CheckBooking() {
  const [code, setCode] = useState("");
  const [lastName, setLastName] = useState("");
  const [booking, setBooking] = useState<Booking | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    setBooking(null);
    try {
      setBooking(await api<Booking>("/api/lookup", "POST", { code, last_name: lastName }));
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  async function refresh() {
    try {
      const data = await api<{ bookings: Booking[] }>("/api/bookings");
      setBooking((old) => data.bookings.find((b) => b.code === old?.code) ?? old);
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <main className="mx-auto flex max-w-2xl flex-col gap-3 p-4">
      <header className="flex items-center justify-between gap-3">
        <h1 className="text-xl font-bold">✈️ Cek booking</h1>
        <Link href="/" className="rounded-lg border px-3 py-1 text-sm">
          Kembali ke chat
        </Link>
      </header>
      <form onSubmit={submit} className="flex flex-col gap-2">
        <input
          required
          maxLength={6}
          aria-label="Kode booking"
          placeholder="Kode booking (6 karakter)"
          value={code}
          onChange={(e) => setCode(e.target.value)}
          className={`${FIELD} uppercase`}
        />
        <input
          required
          maxLength={40}
          aria-label="Nama belakang penumpang"
          placeholder="Nama belakang salah satu penumpang"
          value={lastName}
          onChange={(e) => setLastName(e.target.value)}
          className={FIELD}
        />
        <button disabled={busy} className="rounded-xl bg-sky-700 px-4 py-2 text-white disabled:opacity-50">
          {busy ? "Mencari…" : "Cari booking"}
        </button>
      </form>
      {error && (
        <p role="alert" className="text-sm text-red-600">
          {error}
        </p>
      )}
      {booking && <BookingPanel key={booking.code} booking={booking} onChange={refresh} />}
    </main>
  );
}
