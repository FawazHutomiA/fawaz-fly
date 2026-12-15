"use client";

import { useState } from "react";
import { useDismiss } from "@/components/Select";
import { Icon } from "@/components/ops/ui";

/* Pemilih rentang tanggal: pintasan di kiri, kalender sebulan di kanan.
   Klik pertama = tanggal awal, klik kedua = tanggal akhir. Tanggal "YYYY-MM-DD". */

export type Range = { from: string; to: string } | null;

const WEEKDAYS = ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"];

const iso = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
const parse = (s: string) => new Date(`${s}T00:00:00`);
const addDays = (s: string, n: number) => {
  const d = parse(s);
  d.setDate(d.getDate() + n);
  return iso(d);
};
const short = (s: string) => parse(s).toLocaleDateString("id-ID", { day: "numeric", month: "short" });

export function rangeLabel(range: Range) {
  if (!range) return "Semua tanggal";
  return range.from === range.to ? short(range.from) : `${short(range.from)} – ${short(range.to)}`;
}

export default function DateRange({
  value,
  onChange,
  available,
}: {
  value: Range;
  onChange: (range: Range) => void;
  /** Tanggal yang punya penerbangan; diberi titik di kalender. */
  available: string[];
}) {
  const [open, setOpen] = useState(false);
  const [alignRight, setAlignRight] = useState(false);
  const [start, setStart] = useState<string | null>(null);
  const [hover, setHover] = useState<string | null>(null);
  const today = iso(new Date());
  const [month, setMonth] = useState(() => (value?.from ?? available[0] ?? today).slice(0, 7));
  const ref = useDismiss(open, () => close());
  const has = new Set(available);

  function close() {
    setOpen(false);
    setStart(null);
    setHover(null);
  }

  function apply(range: Range) {
    onChange(range);
    close();
  }

  function pick(day: string) {
    if (!start) {
      setStart(day);
      return;
    }
    apply(day < start ? { from: day, to: start } : { from: start, to: day });
  }

  // Rentang yang disorot: saat memilih, dari tanggal awal ke tanggal yang ditunjuk kursor.
  const lo = start ? (hover && hover < start ? hover : start) : value?.from;
  const hi = start ? (hover && hover > start ? hover : start) : value?.to;

  const first = parse(`${month}-01`);
  const offset = (first.getDay() + 6) % 7; // Senin di kolom pertama
  const days = new Date(first.getFullYear(), first.getMonth() + 1, 0).getDate();
  const cells = [...Array(offset).fill(null), ...Array.from({ length: days }, (_, i) => `${month}-${String(i + 1).padStart(2, "0")}`)];
  const shiftMonth = (n: number) => {
    const d = new Date(first.getFullYear(), first.getMonth() + n, 1);
    setMonth(iso(d).slice(0, 7));
  };

  const presets: [string, Range][] = [
    ["Semua tanggal", null],
    ["Hari ini", { from: today, to: today }],
    ["Besok", { from: addDays(today, 1), to: addDays(today, 1) }],
    ["3 hari ke depan", { from: today, to: addDays(today, 2) }],
    ["7 hari ke depan", { from: today, to: addDays(today, 6) }],
    ["14 hari ke depan", { from: today, to: addDays(today, 13) }],
  ];
  const same = (a: Range, b: Range) => a?.from === b?.from && a?.to === b?.to;

  return (
    <div ref={ref} className="relative">
      <div className={`flex items-center rounded-lg border bg-white text-sm shadow-sm transition ${
        open ? "border-sky-700 ring-2 ring-indigo-100" : value ? "border-sky-700/40" : "border-slate-200 hover:border-slate-300"}`}>
        <button type="button" aria-haspopup="dialog" aria-expanded={open} onClick={(e) => {
            if (open) return close();
            // Buka ke kiri jika panel 520px tidak muat di sisi kanan layar.
            const left = e.currentTarget.getBoundingClientRect().left;
            setAlignRight(left + 528 > window.innerWidth);
            setOpen(true);
          }}
          className="flex items-center gap-2 rounded-lg py-2 pl-3 pr-3 outline-none focus-visible:ring-2 focus-visible:ring-indigo-200">
          <Icon name="calendar" className={`h-4 w-4 ${value ? "text-sky-700" : "text-slate-400"}`} />
          <span className={value ? "font-semibold text-navy" : ""}>{rangeLabel(value)}</span>
        </button>
        {value && (
          <button type="button" aria-label="Hapus filter tanggal" onClick={() => onChange(null)}
            className="mr-1.5 rounded-md p-1 text-slate-400 hover:bg-slate-100 hover:text-navy">
            <Icon name="close" className="h-3.5 w-3.5" />
          </button>
        )}
      </div>

      {open && (
        <div role="dialog" aria-label="Pilih rentang tanggal"
          className={`animate-pop-in absolute ${alignRight ? "right-0" : "left-0"} z-30 mt-1.5 flex w-[min(92vw,520px)] flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl shadow-slate-300/50 sm:flex-row`}>
          <ul className="flex gap-1 overflow-x-auto border-b border-slate-100 p-2 sm:w-44 sm:flex-col sm:border-b-0 sm:border-r">
            {presets.map(([label, range]) => (
              <li key={label}>
                <button type="button" onClick={() => apply(range)}
                  className={`w-full whitespace-nowrap rounded-lg px-3 py-2 text-left text-sm transition ${
                    same(range, value) ? "bg-indigo-50 font-semibold text-sky-700" : "hover:bg-slate-50"}`}>
                  {label}
                </button>
              </li>
            ))}
          </ul>

          <div className="flex-1 p-4">
            <div className="mb-3 flex items-center justify-between">
              <button type="button" aria-label="Bulan sebelumnya" onClick={() => shiftMonth(-1)}
                className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-navy">
                <Icon name="collapse" className="h-4 w-4" />
              </button>
              <p className="text-sm font-bold">
                {first.toLocaleDateString("id-ID", { month: "long", year: "numeric" })}
              </p>
              <button type="button" aria-label="Bulan berikutnya" onClick={() => shiftMonth(1)}
                className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-100 hover:text-navy">
                <Icon name="expand" className="h-4 w-4" />
              </button>
            </div>
            <div className="grid grid-cols-7 text-center text-[11px] font-semibold uppercase text-slate-400">
              {WEEKDAYS.map((d) => (
                <span key={d} className="py-1">{d}</span>
              ))}
            </div>
            <div className="grid grid-cols-7 gap-y-1" onPointerLeave={() => setHover(null)}>
              {cells.map((day, i) => {
                if (!day) return <span key={`x${i}`} />;
                const edge = day === lo || day === hi;
                const inside = !!lo && !!hi && day > lo && day < hi;
                return (
                  <div key={day} className={`relative ${inside ? "bg-indigo-50" : ""} ${
                    day === lo && hi && hi !== lo ? "rounded-l-full bg-indigo-50" : ""} ${
                    day === hi && lo && hi !== lo ? "rounded-r-full bg-indigo-50" : ""}`}>
                    <button
                      type="button"
                      aria-label={parse(day).toLocaleDateString("id-ID", { dateStyle: "full" })}
                      aria-pressed={edge}
                      onClick={() => pick(day)}
                      onPointerEnter={() => setHover(day)}
                      className={`relative mx-auto grid h-9 w-9 place-items-center rounded-full text-sm transition ${
                        edge ? "bg-sky-700 font-semibold text-white shadow-md shadow-indigo-300/50"
                          : day === today ? "font-bold text-sky-700 ring-1 ring-sky-700/30 hover:bg-indigo-100"
                          : has.has(day) ? "text-navy hover:bg-indigo-100" : "text-slate-400 hover:bg-slate-100"
                      }`}
                    >
                      {Number(day.slice(8))}
                      {has.has(day) && !edge && <span className="absolute bottom-1 h-1 w-1 rounded-full bg-sky-700" />}
                    </button>
                  </div>
                );
              })}
            </div>
            <p className="mt-3 flex items-center gap-2 text-xs text-slate-500">
              <span className="h-1.5 w-1.5 rounded-full bg-sky-700" />
              {start ? `Mulai ${short(start)}, pilih tanggal akhir` : "Ada penerbangan. Klik tanggal awal lalu tanggal akhir."}
            </p>
          </div>
        </div>
      )}
    </div>
  );
}
