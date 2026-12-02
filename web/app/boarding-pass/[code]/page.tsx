"use client";

import Link from "next/link";
import { useParams } from "next/navigation";
import qrcode from "qrcode-generator";
import { useEffect, useState } from "react";
import { useAuth } from "@/components/Auth";
import { api } from "@/lib/api";
import { mealName, type Booking } from "@/lib/types";

/** QR tidak memuat nama penumpang: hanya kode booking, kursi, dan token acak. */
function qrImage(text: string) {
  const qr = qrcode(0, "M");
  qr.addData(text);
  qr.make();
  return qr.createDataURL(6, 12);
}

export default function BoardingPass() {
  const code = String(useParams<{ code: string }>().code).toUpperCase();
  const [booking, setBooking] = useState<Booking | null>(null);
  const [message, setMessage] = useState("Memuat…");
  const { user, ready, openLogin } = useAuth();

  useEffect(() => {
    setBooking(null);
    if (!ready || user?.role !== "passenger") return;
    api<{ bookings: Booking[] }>("/api/bookings")
      .then(({ bookings }) => {
        const found = bookings.find((b) => b.code === code);
        if (found?.boarding_passes.length) setBooking(found);
        else
          setMessage(
            "Boarding pass tidak tersedia di akun ini. Buka booking lewat Cek booking, lalu check-in.",
          );
      })
      .catch((e: Error) => setMessage(e.message));
  }, [code, ready, user]);

  return (
    <main className="mx-auto flex max-w-md flex-col gap-3 p-4">
      <header className="flex items-center justify-between gap-3 print:hidden">
        <h1 className="text-xl font-bold">Boarding pass</h1>
        <Link href="/booking" className="rounded-lg border px-3 py-1 text-sm">
          Cek booking
        </Link>
      </header>
      {ready && user?.role !== "passenger" ? (
        <button type="button" onClick={openLogin} className="text-left text-sm underline">
          Masuk dengan akun penumpang pemilik booking.
        </button>
      ) : (
        !booking && <p className="text-sm">{message}</p>
      )}
      {booking?.boarding_passes.map((p) => {
        const extra = booking.extras[p.seat];
        return (
          <article key={p.seat} className="rounded-2xl border-2 border-sky-700 bg-white p-4 text-slate-900">
            <p className="text-sm font-semibold text-sky-700">✈️ Fawaz Fly · SIMULASI, bukan tiket asli</p>
            <p className="text-lg font-bold">{p.name}</p>
            <p>
              {booking.flight_code} {booking.origin} → {booking.destination}
            </p>
            <p className="text-sm">
              {booking.date} · berangkat {booking.departs} (waktu setempat)
            </p>
            <p className="text-3xl font-bold">Kursi {p.seat}</p>
            <p className="text-sm">
              Booking <span className="font-mono">{booking.code}</span>
              {extra?.baggage_kg ? ` · bagasi tambahan ${extra.baggage_kg} kg` : ""}
              {extra?.meal ? ` · ${mealName(extra.meal)}` : ""}
            </p>
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img
              src={qrImage(`FAWAZFLY|${booking.code}|${p.seat}|${p.token}`)}
              alt={`Kode QR boarding pass kursi ${p.seat}`}
              className="mx-auto mt-2 h-44 w-44"
              style={{ imageRendering: "pixelated" }}
            />
          </article>
        );
      })}
      {booking && (
        <button type="button" onClick={() => window.print()} className="rounded-xl border px-4 py-2 print:hidden">
          Cetak
        </button>
      )}
    </main>
  );
}
