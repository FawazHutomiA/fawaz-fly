"use client";

import { FormEvent, useState } from "react";
import { useAuth } from "@/components/Auth";
import SiteNav from "@/components/SiteNav";
import BookingPanel from "@/components/BookingPanel";
import { FieldError, INVALID, useFieldErrors } from "@/components/FormErrors";
import { api } from "@/lib/api";
import type { Booking } from "@/lib/types";

const FIELD = "rounded-xl border border-slate-200 bg-slate-50 px-3 py-2";

export default function CheckBooking() {
  const [code, setCode] = useState("");
  const [lastName, setLastName] = useState("");
  const [booking, setBooking] = useState<Booking | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const { user, ready, openLogin } = useAuth();
  const isPassenger = user?.role === "passenger";
  const { errors, validate, clear } = useFieldErrors();

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    if (!validate(event.currentTarget)) return;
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
    <main className="mx-auto flex max-w-3xl flex-col gap-4 px-4 pb-8">
      <SiteNav current="/booking" onLogout={() => setBooking(null)} />
      <h1 className="text-4xl font-extrabold tracking-tight">Cek booking</h1>
      {ready && !isPassenger && (
        <p className="text-sm">
          {user ? (
            "Cek booking hanya untuk akun penumpang."
          ) : (
            <button type="button" onClick={openLogin} className="underline">
              Masuk atau daftar untuk membuka booking.
            </button>
          )}
        </p>
      )}
      {isPassenger && (
        <p className="text-sm text-slate-500">
          Booking yang ditemukan akan ditautkan ke akun Anda.
        </p>
      )}
      <form onSubmit={submit} noValidate className={isPassenger ? "flex flex-col gap-2" : "hidden"}>
        <input
          required
          name="code"
          minLength={6}
          maxLength={6}
          aria-label="Kode booking"
          aria-invalid={!!errors.code}
          placeholder="Kode booking (6 karakter)"
          value={code}
          onChange={(e) => {
            setCode(e.target.value);
            clear("code");
          }}
          className={`${FIELD} uppercase ${errors.code ? INVALID : ""}`}
        />
        <FieldError message={errors.code} />
        <input
          required
          name="lastName"
          maxLength={40}
          aria-label="Nama belakang"
          aria-invalid={!!errors.lastName}
          placeholder="Nama belakang salah satu penumpang"
          value={lastName}
          onChange={(e) => {
            setLastName(e.target.value);
            clear("lastName");
          }}
          className={`${FIELD} ${errors.lastName ? INVALID : ""}`}
        />
        <FieldError message={errors.lastName} />
        <button disabled={busy} className="rounded-xl bg-sky-700 px-4 py-2 text-white disabled:opacity-50">
          {busy ? "Mencari…" : "Cari booking"}
        </button>
      </form>
      {error && (
        <p role="alert" className="text-sm text-red-600">
          {error}
        </p>
      )}
      {isPassenger && booking && (
        <BookingPanel key={booking.code} booking={booking} onChange={refresh} />
      )}
    </main>
  );
}
