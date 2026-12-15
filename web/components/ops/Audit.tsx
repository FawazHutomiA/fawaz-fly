"use client";

import { useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { TABLE, TABLE_WRAP, TD, TH, type AuditEntry } from "@/lib/ops";
import { EmptyState, SearchInput, TableSkeleton } from "@/components/ops/ui";
import { useQueryState } from "@/lib/url-state";

export default function Audit() {
  const [entries, setEntries] = useState<AuditEntry[] | null>(null);
  const [error, setError] = useState("");
  const [query, setQuery] = useQueryState("q"); // ?q=… di URL

  useEffect(() => {
    api<{ entries: AuditEntry[] }>("/api/ops/audit")
      .then((data) => setEntries(data.entries))
      .catch((e: Error) => setError(e.message));
  }, []);

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (entries ?? []).filter(
      (e) => !q || [e.actor, e.action, e.target, e.detail].some((v) => (v ?? "").toLowerCase().includes(q)),
    );
  }, [entries, query]);

  if (error) return <p role="alert" className="text-sm text-red-600">{error}</p>;
  if (!entries) return <TableSkeleton />;
  if (!entries.length) return <EmptyState title="Belum ada catatan" body="Setiap perubahan oleh petugas akan tercatat di sini." />;

  return (
    <div className="flex flex-col gap-4">
      <SearchInput value={query} onChange={setQuery} placeholder="Cari pelaku, aksi, target…" />
      {!rows.length ? (
        <EmptyState title="Tidak ada yang cocok" body="Ubah kata kunci pencarian." />
      ) : (
        <div className={TABLE_WRAP}>
          <table className={TABLE}>
            <thead>
              <tr>
                <th className={TH}>Waktu</th>
                <th className={TH}>Pelaku</th>
                <th className={TH}>Aksi</th>
                <th className={TH}>Target</th>
                <th className={TH}>Detail</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((e, i) => (
                <tr key={i} className="transition-colors hover:bg-indigo-50/40">
                  <td className={`${TD} whitespace-nowrap text-slate-500`}>
                    {new Date(e.created).toLocaleString("id-ID", { dateStyle: "medium", timeStyle: "short" })}
                  </td>
                  <td className={`${TD} font-semibold`}>{e.actor}</td>
                  <td className={TD}>
                    <span className="rounded-md bg-slate-100 px-2 py-0.5 font-mono text-xs">{e.action}</span>
                  </td>
                  <td className={`${TD} font-mono`}>{e.target}</td>
                  <td className={`${TD} text-slate-500`}>{e.detail || "-"}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="border-t border-slate-100 px-4 py-2.5 text-xs text-slate-500">
            {rows.length} dari {entries.length} catatan
          </p>
        </div>
      )}
    </div>
  );
}
