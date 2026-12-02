"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api";
import { CARD, type AuditEntry } from "@/lib/ops";

export default function Audit() {
  const [entries, setEntries] = useState<AuditEntry[] | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    api<{ entries: AuditEntry[] }>("/api/ops/audit")
      .then((data) => setEntries(data.entries))
      .catch((e: Error) => setError(e.message));
  }, []);

  if (!entries) return <p className="text-sm">{error || "Memuat…"}</p>;
  if (!entries.length) return <p className="text-sm text-slate-500">Belum ada catatan.</p>;
  return (
    <ul className="flex flex-col gap-2">
      {entries.map((e, i) => (
        <li key={i} className={`${CARD} text-sm`}>
          <b>{e.actor}</b> · {e.action} · <span className="font-mono">{e.target}</span>
          {e.detail ? ` · ${e.detail}` : ""}
          <span className="block text-slate-500">{new Date(e.created).toLocaleString("id-ID")}</span>
        </li>
      ))}
    </ul>
  );
}
