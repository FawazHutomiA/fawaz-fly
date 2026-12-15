"use client";

import { useMemo } from "react";
import { badge, DANGER, PRIMARY, STATUS_LABEL, TABLE, TABLE_WRAP, TD, TH, type OpsBooking } from "@/lib/ops";
import { rupiah } from "@/lib/types";
import { Chips, compare, EmptyState, SearchInput, SortHeader, useConfirm } from "@/components/ops/ui";
import { useQueryChoice, useQuerySort, useQueryState } from "@/lib/url-state";

const FILTERS = ["all", "paid", "held", "cancelled"] as const;
const KEYS = ["code", "flight_id", "status", "total"] as const;
type Filter = (typeof FILTERS)[number];

export default function Bookings({
  bookings,
  busy,
  onDecide,
  requestsOnly = false,
}: {
  bookings: OpsBooking[];
  busy: boolean;
  onDecide: (code: string, approve: boolean) => void;
  requestsOnly?: boolean;
}) {
  const confirm = useConfirm();
  // Filter disimpan di URL: ?q=…&status=…&sort=…
  const [query, setQuery] = useQueryState("q");
  const [filter, setFilter] = useQueryChoice<Filter>("status", FILTERS, "all");
  const [sort, setSort] = useQuerySort(KEYS, { key: "code", dir: "asc" });

  const base = requestsOnly ? bookings.filter((b) => b.cancel_request?.status === "open") : bookings;
  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    return base
      .filter((b) => filter === "all" || b.status === filter)
      .filter(
        (b) =>
          !q ||
          [b.code, b.flight_id, b.owner ?? "", ...b.passengers, ...b.seats].some((v) => v.toLowerCase().includes(q)),
      )
      .sort((a, b) => compare(a[sort.key], b[sort.key], sort.dir));
  }, [base, query, filter, sort]);

  async function decide(b: OpsBooking, approve: boolean) {
    const ok = await confirm(
      approve
        ? {
            title: `Setujui pembatalan ${b.code}?`,
            body: `Booking ${b.flight_id} akan dibatalkan dan kursi ${b.seats.join(", ")} dilepas. Tindakan ini tidak bisa dibatalkan.`,
            confirm: "Setujui pembatalan",
            danger: true,
          }
        : { title: `Tolak pembatalan ${b.code}?`, body: "Booking tetap aktif dan penumpang melihat status ditolak.", confirm: "Tolak pengajuan" },
    );
    if (ok) onDecide(b.code, approve);
  }

  const count = (f: Filter) => base.filter((b) => f === "all" || b.status === f).length;

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <SearchInput value={query} onChange={setQuery} placeholder="Cari kode, penerbangan, penumpang…" />
        {!requestsOnly && (
          <Chips<Filter>
            value={filter}
            onChange={setFilter}
            options={[
              { id: "all", label: "Semua", count: count("all") },
              { id: "paid", label: "Lunas", count: count("paid") },
              { id: "held", label: "Ditahan", count: count("held") },
              { id: "cancelled", label: "Batal", count: count("cancelled") },
            ]}
          />
        )}
      </div>

      {!rows.length ? (
        <EmptyState
          title={query || filter !== "all" ? "Tidak ada yang cocok" : requestsOnly ? "Semua sudah diputuskan" : "Belum ada booking"}
          body={
            query || filter !== "all"
              ? "Ubah kata kunci atau filter."
              : requestsOnly
                ? "Pengajuan pembatalan baru dari penumpang akan muncul di sini."
                : "Booking yang dibuat penumpang lewat chat akan muncul di sini."
          }
        />
      ) : (
        <div className={TABLE_WRAP}>
          <table className={TABLE}>
            <thead>
              <tr>
                <SortHeader label="Kode" column="code" sort={sort} onSort={setSort} className={TH} />
                <SortHeader label="Penerbangan" column="flight_id" sort={sort} onSort={setSort} className={TH} />
                <th className={TH}>Kursi</th>
                <SortHeader label="Status" column="status" sort={sort} onSort={setSort} className={TH} />
                <SortHeader label="Total" column="total" sort={sort} onSort={setSort} className={TH} />
                <th className={TH}>Akun</th>
                <th className={TH}>Pembatalan</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((b) => (
                <tr key={b.code + b.flight_id + b.seats.join()} className="transition-colors hover:bg-indigo-50/40">
                  <td className={`${TD} font-mono font-semibold`}>{b.code}</td>
                  <td className={TD}>{b.flight_id}</td>
                  <td className={TD}>
                    {b.seats.join(", ")}
                    {b.passengers.length > 0 && (
                      <span className="block text-xs text-slate-500">{b.passengers.join(", ")}</span>
                    )}
                  </td>
                  <td className={TD}>
                    <span className={badge(b.status)}>{STATUS_LABEL[b.status] ?? b.status}</span>
                    {b.checked_in && <span className="mt-1 block text-xs text-emerald-700">Sudah check-in</span>}
                  </td>
                  <td className={`${TD} whitespace-nowrap tabular-nums`}>{rupiah(b.total)}</td>
                  <td className={`${TD} max-w-48 truncate`}>{b.owner ?? "-"}</td>
                  <td className={TD}>
                    {b.cancel_request ? (
                      <div className="flex flex-col items-start gap-1">
                        <span className={badge(b.cancel_request.status)}>
                          {STATUS_LABEL[b.cancel_request.status] ?? b.cancel_request.status}
                        </span>
                        {b.cancel_request.reason && (
                          <span className="text-xs text-slate-500">{b.cancel_request.reason}</span>
                        )}
                        {b.cancel_request.status === "open" && (
                          <div className="mt-1 flex gap-2">
                            <button type="button" disabled={busy} onClick={() => decide(b, true)} className={PRIMARY}>
                              Setujui
                            </button>
                            <button type="button" disabled={busy} onClick={() => decide(b, false)} className={DANGER}>
                              Tolak
                            </button>
                          </div>
                        )}
                      </div>
                    ) : (
                      <span className="text-slate-400">-</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="border-t border-slate-100 px-4 py-2.5 text-xs text-slate-500">
            Menampilkan {rows.length} dari {base.length} booking
          </p>
        </div>
      )}
    </div>
  );
}
