"use client";

import { FieldError, INVALID, useFieldErrors } from "@/components/FormErrors";
import { FormEvent, useMemo, useState } from "react";
import { BUTTON, DANGER, FIELD, PRIMARY, TABLE, TABLE_WRAP, TD, TH, type OpsFlight } from "@/lib/ops";
import DateRange from "@/components/ops/DateRange";
import { useQueryChoice, useQueryRange, useQuerySort, useQueryState } from "@/lib/url-state";
import { Chips, compare, Drawer, EmptyState, Icon, SearchInput, SortHeader, useConfirm } from "@/components/ops/ui";

type OnDelay = (flightId: string, minutes: number, note: string) => Promise<boolean>;
const FILTERS = ["all", "delay", "ontime", "full"] as const;
type Filter = (typeof FILTERS)[number];
const KEYS = ["flight_id", "date", "occupancy"] as const;
type Key = (typeof KEYS)[number];

const PAGE = 25;
const occupancy = (f: OpsFlight) => Math.round((f.taken / f.capacity) * 100);
const matches = (f: OpsFlight, which: Filter) =>
  which === "all" ||
  (which === "delay" && !!f.delay) ||
  (which === "ontime" && !f.delay) ||
  (which === "full" && occupancy(f) >= 90);

export default function Flights({
  flights,
  canManage,
  busy,
  onDelay,
}: {
  flights: OpsFlight[];
  canManage: boolean;
  busy: boolean;
  onDelay: OnDelay;
}) {
  // Filter disimpan di URL: ?q=…&status=…&from=…&to=…&sort=…
  const [query, setQuery] = useQueryState("q");
  const [filter, setFilter] = useQueryChoice<Filter>("status", FILTERS, "all");
  const [range, setRange] = useQueryRange();
  const [sort, setSort] = useQuerySort(KEYS, { key: "date", dir: "asc" });
  const [shown, setShown] = useState(PAGE);
  const [editing, setEditing] = useState<OpsFlight | null>(null);

  const dates = useMemo(() => [...new Set(flights.map((f) => f.date))].sort(), [flights]);
  const scoped = useMemo(
    () => (range ? flights.filter((f) => f.date >= range.from && f.date <= range.to) : flights),
    [flights, range],
  );

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    const value = (f: OpsFlight) =>
      sort.key === "occupancy" ? occupancy(f) : sort.key === "date" ? `${f.date} ${f.departs}` : f.flight_id;
    return scoped
      .filter((f) => matches(f, filter))
      .filter((f) => !q || [f.flight_id, f.origin, f.destination].some((v) => v.toLowerCase().includes(q)))
      .sort((a, b) => compare(value(a), value(b), sort.dir));
  }, [scoped, query, filter, sort]);

  const reset = <T,>(set: (v: T) => void) => (v: T) => {
    set(v);
    setShown(PAGE);
  };

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <SearchInput value={query} onChange={reset(setQuery)} placeholder="Cari nomor, kota asal/tujuan…" />
        <DateRange value={range} onChange={reset(setRange)} available={dates} />
        <div className="ml-auto">
          <Chips<Filter>
            value={filter}
            onChange={reset(setFilter)}
            options={[
              { id: "all", label: "Semua", count: scoped.length },
              { id: "delay", label: "Delay", count: scoped.filter((f) => matches(f, "delay")).length },
              { id: "ontime", label: "Tepat waktu" },
              { id: "full", label: "Hampir penuh", count: scoped.filter((f) => matches(f, "full")).length },
            ]}
          />
        </div>
      </div>

      {!rows.length ? (
        <EmptyState title="Tidak ada penerbangan yang cocok" body="Ubah kata kunci, tanggal, atau filter." />
      ) : (
        <div className={TABLE_WRAP}>
          <table className={TABLE}>
            <thead>
              <tr>
                <SortHeader label="Penerbangan" column="flight_id" sort={sort} onSort={setSort} className={TH} />
                <SortHeader label="Jadwal" column="date" sort={sort} onSort={setSort} className={TH} />
                <SortHeader label="Okupansi" column="occupancy" sort={sort} onSort={setSort} className={TH} />
                <th className={TH}>Status</th>
                {canManage && <th className={TH}><span className="sr-only">Aksi</span></th>}
              </tr>
            </thead>
            <tbody>
              {rows.slice(0, shown).map((f) => {
                const percent = occupancy(f);
                return (
                  <tr key={f.flight_id} className="transition-colors hover:bg-indigo-50/40">
                    <td className={TD}>
                      <span className="font-semibold">{f.flight_id.split("-")[0]}</span>
                      <span className="block text-xs text-slate-500">
                        {f.origin} → {f.destination}
                      </span>
                    </td>
                    <td className={`${TD} whitespace-nowrap`}>
                      {f.date}
                      <span className="block text-xs text-slate-500">{f.departs} waktu setempat</span>
                    </td>
                    <td className={`${TD} w-56`}>
                      <div className="flex items-center gap-2" title={`${f.taken}/${f.capacity} kursi`}>
                        <div className="h-2 flex-1 rounded-full bg-slate-100" aria-hidden>
                          <div className={`h-2 rounded-full ${percent >= 90 ? "bg-navy" : "bg-sky-700"}`} style={{ width: `${percent}%` }} />
                        </div>
                        <span className="w-10 text-right text-xs font-semibold tabular-nums">{percent}%</span>
                      </div>
                      <span className="text-xs text-slate-500">
                        {f.taken}/{f.capacity} kursi · {f.booked} dari aplikasi
                      </span>
                    </td>
                    <td className={TD}>
                      {f.delay ? (
                        <span className="inline-flex items-start gap-1.5 text-amber-700">
                          <Icon name="clock" className="mt-0.5 h-4 w-4" />
                          <span>
                            <span className="whitespace-nowrap">+{f.delay.minutes} menit</span>
                            <span className="block whitespace-nowrap font-semibold">
                              → {f.delay.new_departs.replace(`${f.date} `, "")}
                            </span>
                            {f.delay.note && <span className="block text-xs text-slate-500">{f.delay.note}</span>}
                          </span>
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1.5 whitespace-nowrap text-emerald-700">
                          <Icon name="check" className="h-4 w-4" />
                          Tepat waktu
                        </span>
                      )}
                    </td>
                    {canManage && (
                      <td className={`${TD} text-right`}>
                        <button type="button" onClick={() => setEditing(f)} className={BUTTON}>
                          Atur delay
                        </button>
                      </td>
                    )}
                  </tr>
                );
              })}
            </tbody>
          </table>
          <div className="flex items-center justify-between border-t border-slate-100 px-4 py-2.5 text-xs text-slate-500">
            <span>
              Menampilkan {Math.min(shown, rows.length)} dari {rows.length} penerbangan
            </span>
            {shown < rows.length && (
              <button type="button" onClick={() => setShown(shown + PAGE)} className="font-semibold text-sky-700 hover:underline">
                Tampilkan lebih banyak
              </button>
            )}
          </div>
        </div>
      )}

      {editing && (
        <Drawer
          title={`Delay ${editing.flight_id.split("-")[0]}`}
          subtitle={`${editing.origin} → ${editing.destination} · ${editing.date}, ${editing.departs}`}
          onClose={() => setEditing(null)}
        >
          <DelayForm
            key={editing.flight_id}
            flight={editing}
            busy={busy}
            onDelay={async (id, minutes, note) => {
              if (await onDelay(id, minutes, note)) setEditing(null);
              return true;
            }}
          />
        </Drawer>
      )}
    </div>
  );
}

const PRESETS = [30, 60, 90, 120, 180];

function DelayForm({ flight, busy, onDelay }: { flight: OpsFlight; busy: boolean; onDelay: OnDelay }) {
  const confirm = useConfirm();
  const [minutes, setMinutes] = useState(String(flight.delay?.minutes ?? ""));
  const [note, setNote] = useState(flight.delay?.note ?? "");
  const { errors, validate, clear: clearError } = useFieldErrors();
  const value = Number(minutes);
  const preview = value >= 15 && value <= 720 && Number.isInteger(value) ? shift(flight.departs, value) : null;

  function submit(event: FormEvent) {
    event.preventDefault();
    if (!validate(event.currentTarget)) return;
    onDelay(flight.flight_id, value, note);
  }

  async function clear() {
    const ok = await confirm({
      title: "Hapus delay?",
      body: `Jadwal ${flight.flight_id.split("-")[0]} kembali ke ${flight.departs}.`,
      confirm: "Hapus delay",
      danger: true,
    });
    if (ok) onDelay(flight.flight_id, 0, "");
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-5">
      <div>
        <p className="mb-2 text-sm font-semibold">Lama delay</p>
        <div className="flex flex-wrap gap-2">
          {PRESETS.map((p) => (
            <button
              key={p}
              type="button"
              onClick={() => {
                setMinutes(String(p));
                clearError("minutes");
              }}
              className={`rounded-lg border px-3 py-1.5 text-sm font-medium transition ${
                value === p ? "border-sky-700 bg-sky-700 text-white" : "border-slate-200 hover:border-sky-700 hover:text-sky-700"
              }`}
            >
              {p < 60 ? `${p} mnt` : `${p / 60} jam`}
            </button>
          ))}
        </div>
        <label className="mt-3 flex items-center gap-2 text-sm">
          <input required name="minutes" type="number" min={15} max={720} data-label="Lama delay"
            aria-label={`Menit delay ${flight.flight_id}`} aria-invalid={!!errors.minutes} placeholder="Menit"
            value={minutes} onChange={(e) => { setMinutes(e.target.value); clearError("minutes"); }}
            className={`${FIELD} w-28 ${errors.minutes ? INVALID : ""}`} />
          <span className="text-slate-500">menit (15–720)</span>
        </label>
        <FieldError message={errors.minutes} className="mt-1.5" />
      </div>

      <label className="flex flex-col gap-2 text-sm">
        <span className="font-semibold">Catatan untuk penumpang</span>
        <textarea maxLength={200} rows={3} aria-label={`Catatan delay ${flight.flight_id}`}
          placeholder="Mis. menunggu pesawat dari rotasi sebelumnya" value={note} onChange={(e) => setNote(e.target.value)}
          className={`${FIELD} resize-none`} />
        <span className="self-end text-xs text-slate-400">{note.length}/200</span>
      </label>

      <div className="rounded-xl bg-slate-50 p-4 text-sm">
        <p className="text-xs font-semibold uppercase tracking-wide text-slate-500">Pratinjau jadwal</p>
        <p className="mt-1 text-lg font-bold">
          <span className={preview ? "text-slate-400 line-through" : ""}>{flight.departs}</span>
          {preview && <span className="ml-2 text-amber-700">→ {preview}</span>}
        </p>
        <p className="text-xs text-slate-500">Penumpang terdampak bisa reschedule tanpa biaya.</p>
      </div>

      <div className="flex flex-wrap gap-2">
        <button disabled={busy} className={`${PRIMARY} px-4! py-2!`}>
          Simpan delay
        </button>
        {flight.delay && (
          <button type="button" disabled={busy} onClick={clear} className={`${DANGER} px-4! py-2!`}>
            Hapus delay
          </button>
        )}
      </div>
    </form>
  );
}

/** Tambah menit ke jam "HH:MM" untuk pratinjau (tanpa melihat pergantian hari). */
function shift(time: string, minutes: number) {
  const [h, m] = time.split(":").map(Number);
  const total = h * 60 + m + minutes;
  const day = total >= 1440 ? " (+1 hari)" : "";
  const t = total % 1440;
  return `${String(Math.floor(t / 60)).padStart(2, "0")}:${String(t % 60).padStart(2, "0")}${day}`;
}
