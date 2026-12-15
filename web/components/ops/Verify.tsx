"use client";

import { FormEvent, useState } from "react";
import { api } from "@/lib/api";
import { CARD, FIELD, PRIMARY } from "@/lib/ops";

type Result =
  | { valid: true; name: string; seat: string; flight_id: string }
  | { valid: false; reason: string };

export default function Verify() {
  const [content, setContent] = useState("");
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setResult(null);
    try {
      setResult(await api<Result>("/api/ops/verify", "POST", { content }));
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <div className="flex max-w-2xl flex-col gap-4">
      <form onSubmit={submit} className={`${CARD} flex flex-col gap-3`}>
        <div>
          <h2 className="font-semibold">Verifikasi boarding pass</h2>
          <p className="text-sm text-slate-500">Tempel teks hasil pindai QR boarding pass penumpang.</p>
        </div>
        <input
          required
          maxLength={200}
          aria-label="Teks QR"
          placeholder="FAWAZFLY|KODE|KURSI|TOKEN"
          value={content}
          onChange={(e) => setContent(e.target.value)}
          className={`${FIELD} font-mono`}
        />
        <button className={`${PRIMARY} self-start`}>Verifikasi</button>
      </form>
      <div role="status">
        {error && <p className="text-sm text-red-600">{error}</p>}
        {result &&
          (result.valid ? (
            <div className="rounded-2xl border border-emerald-200 bg-emerald-50 p-4 text-emerald-800">
              <p className="font-semibold">Sah</p>
              <p className="text-sm">
                {result.name} · kursi {result.seat} · {result.flight_id}
              </p>
            </div>
          ) : (
            <div className="rounded-2xl border border-red-200 bg-red-50 p-4 text-red-800">
              <p className="font-semibold">Tidak sah</p>
              <p className="text-sm">{result.reason}</p>
            </div>
          ))}
      </div>
    </div>
  );
}
