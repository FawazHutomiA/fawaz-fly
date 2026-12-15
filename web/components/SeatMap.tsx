"use client";

import { useEffect, useState } from "react";
import { useAuth } from "@/components/Auth";
import { api } from "@/lib/api";
import { rupiah, type Flight, type Seat } from "@/lib/types";

type View = { flight: Flight; seats: Seat[] };
const MAX_SEATS = 4;

export default function SeatMap({
  flightId,
  onClose,
  onHeld,
}: {
  flightId: string;
  onClose: () => void;
  onHeld: () => void;
}) {
  const [view, setView] = useState<View | null>(null);
  const [selected, setSelected] = useState<string[]>([]);
  const [message, setMessage] = useState("");
  const [busy, setBusy] = useState(false);
  const [version, setVersion] = useState(0); // naikkan untuk memuat ulang peta
  const { user, openLogin } = useAuth();
  const staff = user !== null && user.role !== "passenger";

  useEffect(() => {
    let active = true;
    api<View>(`/api/flights/${encodeURIComponent(flightId)}/seats`)
      .then((data) => {
        if (!active) return;
        setView(data);
        setSelected(data.seats.filter((s) => s.mine).map((s) => s.seat));
      })
      .catch((e: Error) => active && setMessage(e.message));
    return () => {
      active = false;
    };
  }, [flightId, version]);

  function toggle(seat: string) {
    setMessage("");
    if (selected.includes(seat)) setSelected(selected.filter((s) => s !== seat));
    else if (selected.length >= MAX_SEATS) setMessage(`Maksimal ${MAX_SEATS} kursi.`);
    else setSelected([...selected, seat]);
  }

  async function hold() {
    if (!selected.length) {
      setMessage("Pilih minimal satu kursi dulu.");
      return;
    }
    setBusy(true);
    try {
      await api("/api/holds", "POST", { flight_id: flightId, seats: selected });
      onHeld();
      onClose();
    } catch (e) {
      setMessage((e as Error).message);
      setVersion((v) => v + 1);
    } finally {
      setBusy(false);
    }
  }

  const rows = new Map<number, Seat[]>();
  view?.seats.forEach((s) => {
    const row = parseInt(s.seat, 10);
    rows.set(row, [...(rows.get(row) ?? []), s]);
  });
  const total = view?.seats
    .filter((s) => selected.includes(s.seat))
    .reduce((sum, s) => sum + s.price, 0);
  const last = view?.seats.find((s) => s.seat === selected.at(-1));

  return (
    <div className="fixed inset-0 z-10 flex justify-end bg-black/40" onClick={onClose}>
      <section
        role="dialog"
        aria-modal="true"
        aria-label={`Peta kursi ${flightId}`}
        className="flex h-full w-full max-w-sm flex-col gap-3 bg-white p-4"
        onClick={(e) => e.stopPropagation()}
      >
        <header className="flex items-center justify-between">
          <h2 className="font-semibold">Kursi {flightId}</h2>
          <button type="button" onClick={onClose} className="rounded-full border border-slate-200 bg-white px-4 py-1.5 text-sm font-medium">
            Tutup
          </button>
        </header>
        <p className="text-sm text-slate-500">
          Biru: kosong · Hijau: pilihan Anda · Abu: terisi · Garis kuning: pintu darurat. Baris 1–3
          kelas bisnis.
        </p>
        <div className="flex-1 overflow-y-auto">
          {!view && !message && <p className="text-sm">Memuat…</p>}
          {[...rows.entries()].map(([row, seats]) => (
            <div key={row} className="mb-1 flex items-center justify-center gap-1">
              <span className="w-6 text-right text-xs text-slate-500">{row}</span>
              {seats.map((s, i) => (
                <button
                  key={s.seat}
                  type="button"
                  disabled={!s.available || busy}
                  onClick={() => toggle(s.seat)}
                  aria-pressed={selected.includes(s.seat)}
                  aria-label={`${s.seat} ${s.available ? rupiah(s.price) : "terisi"}`}
                  className={[
                    "h-8 w-8 rounded text-xs",
                    i === seats.length / 2 ? "ml-5" : "",
                    s.exit_row ? "border-2 border-amber-400" : "",
                    !s.available
                      ? "bg-slate-300 text-slate-500"
                      : selected.includes(s.seat)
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
        <footer className="flex flex-col gap-2 border-t border-slate-200 pt-3">
          <p className={`min-h-10 text-sm ${message ? "font-medium text-red-600" : ""}`} aria-live="polite">
            {message ||
              (selected.length
                ? `Dipilih: ${selected.join(", ")} · ${rupiah(total ?? 0)}` +
                  (last ? ` (terakhir ${last.seat}: ${rupiah(last.price)})` : "")
                : "Pilih sampai 4 kursi.")}
          </p>
          <button
            type="button"
            onClick={user ? hold : openLogin}
            disabled={busy || staff}
            className="rounded-xl bg-sky-700 px-4 py-2 text-white disabled:opacity-50"
          >
            {staff
              ? "Akun petugas tidak bisa memesan"
              : !user
                ? "Masuk untuk menahan kursi"
                : busy
                  ? "Memproses…"
                  : "Tahan kursi 10 menit"}
          </button>
        </footer>
      </section>
    </div>
  );
}
