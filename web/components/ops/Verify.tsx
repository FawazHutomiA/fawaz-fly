"use client";

import { FormEvent, useState } from "react";
import { api } from "@/lib/api";
import { BUTTON, FIELD } from "@/lib/ops";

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
    <form onSubmit={submit} className="flex flex-col gap-2">
      <label className="text-sm">Teks hasil pindai QR boarding pass</label>
      <input
        required
        maxLength={200}
        aria-label="Teks QR"
        placeholder="FAWAZFLY|KODE|KURSI|TOKEN"
        value={content}
        onChange={(e) => setContent(e.target.value)}
        className={FIELD}
      />
      <button className={`${BUTTON} self-start`}>Verifikasi</button>
      <p role="status" className="text-sm">
        {error}
        {result &&
          (result.valid
            ? `✅ SAH: ${result.name}, kursi ${result.seat}, ${result.flight_id}`
            : `❌ TIDAK SAH: ${result.reason}`)}
      </p>
    </form>
  );
}
