"use client";

import { useEffect, useState } from "react";
import { rupiah, type Flight, type Seat } from "@/lib/types";

type View = { flight: Flight; seats: Seat[] };

export default function SeatMap({ flightId, onClose }: { flightId: string; onClose: () => void }) {
  const [view, setView] = useState<View | null>(null);
  const [error, setError] = useState("");
  const [selected, setSelected] = useState<Seat | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    setView(null);
    setSelected(null);
    setError("");
    fetch(`/api/flights/${encodeURIComponent(flightId)}/seats`, { signal: controller.signal })
      .then(async (r) => {
        if (!r.ok) throw new Error("Peta kursi tidak tersedia.");
        setView(await r.json());
      })
      .catch((e: Error) => {
        if (e.name !== "AbortError") setError(e.message);
      });
    return () => controller.abort();
  }, [flightId]);

  const rows = new Map<number, Seat[]>();
  view?.seats.forEach((s) => {
    const row = parseInt(s.seat, 10);
    rows.set(row, [...(rows.get(row) ?? []), s]);
  });

  return (
    <div className="fixed inset-0 z-10 flex justify-end bg-black/40" onClick={onClose}>
      <section
        role="dialog"
        aria-modal="true"
        aria-label={`Peta kursi ${flightId}`}
        className="flex h-full w-full max-w-sm flex-col gap-3 bg-white p-4 dark:bg-slate-900"
        onClick={(e) => e.stopPropagation()}
      >
        <header className="flex items-center justify-between">
          <h2 className="font-semibold">Kursi {flightId}</h2>
          <button type="button" onClick={onClose} className="rounded-lg border px-3 py-1 text-sm">
            Tutup
          </button>
        </header>
        <p className="text-sm text-slate-500">
          Biru: kosong · Abu: terisi · Garis kuning: pintu darurat. Pemesanan tersedia di tahap
          berikutnya.
        </p>
        <p className="min-h-6 text-sm" aria-live="polite">
          {error ||
            (selected
              ? `${selected.seat} · ${selected.cabin === "business" ? "Bisnis" : "Ekonomi"} · ${rupiah(selected.price)}`
              : view
                ? "Klik kursi untuk melihat harga."
                : "Memuat…")}
        </p>
        <div className="flex-1 overflow-y-auto">
          {[...rows.entries()].map(([row, seats]) => (
            <div key={row} className="mb-1 flex items-center justify-center gap-1">
              <span className="w-6 text-right text-xs text-slate-500">{row}</span>
              {seats.map((s, i) => (
                <button
                  key={s.seat}
                  type="button"
                  disabled={!s.available}
                  onClick={() => setSelected(s)}
                  aria-label={`${s.seat} ${s.available ? "kosong" : "terisi"}`}
                  className={[
                    "h-8 w-8 rounded text-xs",
                    i === seats.length / 2 ? "ml-5" : "",
                    s.exit_row ? "border-2 border-amber-400" : "",
                    !s.available
                      ? "bg-slate-300 text-slate-500 dark:bg-slate-700"
                      : selected?.seat === s.seat
                        ? "bg-emerald-600 text-white"
                        : "bg-sky-600 text-white hover:bg-sky-700",
                  ].join(" ")}
                >
                  {s.seat.slice(-1)}
                </button>
              ))}
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}
