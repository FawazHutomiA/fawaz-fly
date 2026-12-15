"use client";

import { useState } from "react";
import { badge, CARD, STATUS_LABEL, type Overview as Data } from "@/lib/ops";
import { rupiah } from "@/lib/types";
import { Icon, type IconName } from "@/components/ops/ui";

/* Halaman ringkasan: angka utama, grafik okupansi per hari dan per rute, serta daftar tindakan. */

type Go = (tab: "requests" | "bookings" | "flights", query?: string) => void;

const percent = (taken: number, capacity: number) => (capacity ? Math.round((taken / capacity) * 100) : 0);
const dayLabel = (date: string) =>
  new Date(`${date}T00:00:00`).toLocaleDateString("id-ID", { weekday: "short", day: "numeric", month: "short" });

export default function Overview({ data, onGo }: { data: Data; onGo: Go }) {
  const seats = data.flights.reduce((s, f) => s + f.capacity, 0);
  const taken = data.flights.reduce((s, f) => s + f.taken, 0);
  const delayed = data.flights.filter((f) => f.delay);
  const open = data.bookings.filter((b) => b.cancel_request?.status === "open");
  const paid = data.bookings.filter((b) => b.status === "paid");
  const revenue = paid.reduce((s, b) => s + b.total, 0);

  const byDay = group(data.flights, (f) => f.date)
    .map(([date, list]) => ({
      key: date,
      label: dayLabel(date),
      value: percent(sum(list, "taken"), sum(list, "capacity")),
      detail: `${list.length} penerbangan · ${sum(list, "taken")}/${sum(list, "capacity")} kursi`,
    }))
    .sort((a, b) => a.key.localeCompare(b.key));

  const byRoute = group(data.flights, (f) => `${f.origin} → ${f.destination}`)
    .map(([route, list]) => ({
      key: route,
      label: route,
      value: percent(sum(list, "taken"), sum(list, "capacity")),
      detail: `${list.length} penerbangan`,
    }))
    .sort((a, b) => b.value - a.value)
    .slice(0, 6);

  return (
    <div className="flex flex-col gap-6">
      <section className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        <Tile icon="flights" label="Penerbangan" value={data.flights.length} note={`${delayed.length} sedang delay`}
          onClick={() => onGo("flights")} />
        <Tile icon="bookings" label="Booking aplikasi" value={data.bookings.length}
          note={`${paid.length} lunas · ${rupiah(revenue)}`} onClick={() => onGo("bookings")} />
        <Tile icon="requests" label="Menunggu keputusan" value={open.length} note="pengajuan pembatalan"
          highlight={open.length > 0} onClick={() => onGo("requests")} />
        <Tile icon="seat" label="Okupansi" value={`${percent(taken, seats)}%`}
          note={`${taken.toLocaleString("id-ID")}/${seats.toLocaleString("id-ID")} kursi`} meter={percent(taken, seats)} />
      </section>

      <section className="grid gap-6 xl:grid-cols-3">
        <ChartCard title="Okupansi per hari" subtitle="Persentase kursi terisi, semua penerbangan pada tanggal itu"
          className="xl:col-span-2" rows={byDay} unit="%">
          <ColumnChart rows={byDay} />
        </ChartCard>
        <ChartCard title="Rute terpadat" subtitle="Rata-rata okupansi, 6 rute teratas" rows={byRoute} unit="%">
          <BarList rows={byRoute} />
        </ChartCard>
      </section>

      <section className="grid gap-6 lg:grid-cols-2">
        <ActionList
          title="Perlu keputusan"
          empty="Tidak ada pengajuan pembatalan yang menunggu."
          onMore={open.length ? () => onGo("requests") : undefined}
          items={open.slice(0, 5).map((b) => ({
            key: b.code,
            main: b.code,
            sub: `${b.flight_id} · ${b.cancel_request?.reason || "tanpa alasan"}`,
            badge: "open",
          }))}
        />
        <ActionList
          title="Penerbangan delay"
          empty="Semua penerbangan tepat waktu."
          onMore={delayed.length ? () => onGo("flights", "status=delay") : undefined}
          items={delayed.slice(0, 5).map((f) => ({
            key: f.flight_id,
            main: `${f.flight_id.split("-")[0]} · ${f.origin} → ${f.destination}`,
            sub: `${f.date}, ${f.departs} → ${f.delay!.new_departs.replace(`${f.date} `, "")} (+${f.delay!.minutes} menit)`,
            badge: "held",
            badgeText: "Delay",
          }))}
        />
      </section>
    </div>
  );
}

/* ---------- Kartu angka ---------- */

function Tile({
  icon,
  label,
  value,
  note,
  highlight,
  meter,
  onClick,
}: {
  icon: IconName;
  label: string;
  value: string | number;
  note: string;
  highlight?: boolean;
  meter?: number;
  onClick?: () => void;
}) {
  const body = (
    <>
      <div className="flex items-center justify-between">
        <p className="text-sm font-medium text-slate-500">{label}</p>
        <span className={`grid h-9 w-9 place-items-center rounded-xl ${highlight ? "bg-amber-100 text-amber-700" : "bg-indigo-50 text-sky-700"}`}>
          <Icon name={icon} className="h-[18px] w-[18px]" />
        </span>
      </div>
      <p className="mt-2 text-3xl font-extrabold tracking-tight">{value}</p>
      {meter !== undefined && (
        <div className="mt-2 h-1.5 rounded-full bg-slate-100" aria-hidden>
          <div className="animate-grow-x h-1.5 rounded-full bg-sky-700" style={{ width: `${meter}%` }} />
        </div>
      )}
      <p className="mt-1 truncate text-xs text-slate-500">{note}</p>
    </>
  );
  const style = `${CARD} text-left transition ${highlight ? "ring-2 ring-amber-300" : ""}`;
  return onClick ? (
    <button type="button" onClick={onClick} className={`${style} hover:-translate-y-0.5 hover:shadow-md`}>
      {body}
    </button>
  ) : (
    <div className={style}>{body}</div>
  );
}

/* ---------- Grafik ---------- */

type Row = { key: string; label: string; value: number; detail: string };

function ChartCard({
  title,
  subtitle,
  rows,
  unit,
  className = "",
  children,
}: {
  title: string;
  subtitle: string;
  rows: Row[];
  unit: string;
  className?: string;
  children: React.ReactNode;
}) {
  const [table, setTable] = useState(false);
  return (
    <section className={`${CARD} ${className}`}>
      <header className="mb-4 flex items-start justify-between gap-3">
        <div>
          <h2 className="font-bold">{title}</h2>
          <p className="text-xs text-slate-500">{subtitle}</p>
        </div>
        <button type="button" onClick={() => setTable(!table)} aria-pressed={table}
          className="whitespace-nowrap rounded-lg px-2 py-1 text-xs font-medium text-slate-500 hover:bg-slate-100 hover:text-navy">
          {table ? "Lihat grafik" : "Lihat tabel"}
        </button>
      </header>
      {!rows.length ? (
        <p className="py-10 text-center text-sm text-slate-500">Belum ada data.</p>
      ) : table ? (
        <div className="max-h-64 overflow-y-auto">
          <table className="w-full text-sm">
            <tbody>
              {rows.map((r) => (
                <tr key={r.key} className="border-t border-slate-100">
                  <td className="py-1.5">{r.label}</td>
                  <td className="py-1.5 text-xs text-slate-500">{r.detail}</td>
                  <td className="py-1.5 text-right font-semibold tabular-nums">{r.value}{unit}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        children
      )}
    </section>
  );
}

/** Kolom vertikal satu seri, skala tetap 0–100%. Arahkan kursor atau fokus untuk detail. */
function ColumnChart({ rows }: { rows: Row[] }) {
  const [active, setActive] = useState<string | null>(null);
  const ticks = [100, 75, 50, 25, 0];
  const peak = rows.reduce((best, r) => (r.value > best.value ? r : best), rows[0]);

  return (
    <div className="relative flex h-64 gap-2 pl-9">
      <div className="pointer-events-none absolute inset-x-0 bottom-6 top-0">
        {ticks.map((t) => (
          <div key={t} className="absolute inset-x-0 flex items-center gap-2" style={{ bottom: `${t}%` }}>
            <span className="w-7 translate-y-1/2 text-right text-[10px] tabular-nums text-slate-400">{t}%</span>
            <span className={`h-px flex-1 ${t === 0 ? "bg-slate-300" : "bg-slate-100"}`} />
          </div>
        ))}
      </div>
      {rows.map((r) => {
        const on = active === r.key;
        return (
          <div
            key={r.key}
            tabIndex={0}
            role="img"
            aria-label={`${r.label}: ${r.value}% (${r.detail})`}
            onPointerEnter={() => setActive(r.key)}
            onPointerLeave={() => setActive(null)}
            onFocus={() => setActive(r.key)}
            onBlur={() => setActive(null)}
            className="group relative flex-1 cursor-default outline-none"
          >
            <div className="absolute inset-x-0 bottom-6 top-0 flex items-end justify-center">
              <div
                className={`animate-grow-y w-full max-w-6 rounded-t-[4px] transition-colors ${on ? "bg-sky-800" : "bg-sky-700"}`}
                style={{ height: `${r.value}%` }}
              />
              {r.key === peak.key && !on && (
                <span className="absolute text-[10px] font-semibold text-navy" style={{ bottom: `calc(${r.value}% + 4px)` }}>
                  {r.value}%
                </span>
              )}
              {on && (
                <div className="absolute z-10 w-max -translate-y-2 rounded-lg bg-navy px-2.5 py-1.5 text-xs text-white shadow-lg"
                  style={{ bottom: `${r.value}%` }}>
                  <p className="text-sm font-bold">{r.value}%</p>
                  <p className="text-slate-300">{r.label}</p>
                  <p className="text-slate-400">{r.detail}</p>
                </div>
              )}
            </div>
            <span className="absolute bottom-0 w-full truncate text-center text-[10px] text-slate-500">
              {r.label.split(" ").slice(1).join(" ")}
            </span>
          </div>
        );
      })}
    </div>
  );
}

/** Batang horizontal dengan nilai di ujung. */
function BarList({ rows }: { rows: Row[] }) {
  return (
    <ul className="flex flex-col gap-3">
      {rows.map((r) => (
        <li key={r.key} title={`${r.label}: ${r.value}% · ${r.detail}`} className="group">
          <div className="mb-1 flex justify-between text-xs">
            <span className="font-medium">{r.label}</span>
            <span className="text-slate-500">{r.detail}</span>
          </div>
          <div className="flex items-center gap-2">
            <div className="h-3 flex-1 rounded-full bg-slate-100">
              <div className="animate-grow-x h-3 rounded-r-[4px] rounded-l-full bg-sky-700 transition-colors group-hover:bg-sky-800"
                style={{ width: `${r.value}%` }} />
            </div>
            <span className="w-9 text-right text-xs font-semibold tabular-nums">{r.value}%</span>
          </div>
        </li>
      ))}
    </ul>
  );
}

/* ---------- Daftar tindakan ---------- */

function ActionList({
  title,
  empty,
  items,
  onMore,
}: {
  title: string;
  empty: string;
  items: { key: string; main: string; sub: string; badge: string; badgeText?: string }[];
  onMore?: () => void;
}) {
  return (
    <section className={CARD}>
      <header className="mb-3 flex items-center justify-between">
        <h2 className="font-bold">{title}</h2>
        {onMore && (
          <button type="button" onClick={onMore} className="text-xs font-semibold text-sky-700 hover:underline">
            Lihat semua →
          </button>
        )}
      </header>
      {items.length ? (
        <ul className="divide-y divide-slate-100">
          {items.map((i) => (
            <li key={i.key} className="flex items-center justify-between gap-3 py-2.5">
              <div className="min-w-0">
                <p className="truncate text-sm font-semibold">{i.main}</p>
                <p className="truncate text-xs text-slate-500">{i.sub}</p>
              </div>
              <span className={badge(i.badge)}>{i.badgeText ?? STATUS_LABEL[i.badge]}</span>
            </li>
          ))}
        </ul>
      ) : (
        <p className="flex items-center gap-2 py-4 text-sm text-slate-500">
          <Icon name="check" className="h-4 w-4 text-emerald-600" />
          {empty}
        </p>
      )}
    </section>
  );
}

/* ---------- Bantuan ---------- */

function group<T>(list: T[], key: (item: T) => string): [string, T[]][] {
  const map = new Map<string, T[]>();
  for (const item of list) map.set(key(item), [...(map.get(key(item)) ?? []), item]);
  return [...map.entries()];
}

function sum<T extends Record<K, number>, K extends string>(list: T[], key: K) {
  return list.reduce((s, item) => s + item[key], 0);
}
