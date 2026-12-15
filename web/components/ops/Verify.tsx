"use client";

import { FormEvent, useState } from "react";
import { FieldError, INVALID, useFieldErrors } from "@/components/FormErrors";
import { api } from "@/lib/api";
import { CARD, FIELD, PRIMARY } from "@/lib/ops";

type Result =
  | { valid: true; name: string; seat: string; flight_id: string }
  | { valid: false; reason: string };

export default function Verify() {
  const [content, setContent] = useState("");
  const [result, setResult] = useState<Result | null>(null);
  const [error, setError] = useState("");
  const { errors, validate, clear } = useFieldErrors();

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setResult(null);
    if (!validate(event.currentTarget)) return;
    try {
      setResult(await api<Result>("/api/ops/verify", "POST", { content }));
    } catch (e) {
      setError((e as Error).message);
    }
  }

  return (
    <div className="flex max-w-2xl flex-col gap-4">
      <form onSubmit={submit} noValidate className={`${CARD} flex flex-col gap-3`}>
        <div>
          <h2 className="font-semibold">Verifikasi boarding pass</h2>
          <p className="text-sm text-slate-500">Tempel teks hasil pindai QR boarding pass penumpang.</p>
        </div>
        <div className="flex flex-col gap-1">
          <input
            required
            name="content"
            maxLength={200}
            aria-label="Teks QR"
            aria-invalid={!!errors.content}
            placeholder="FAWAZFLY|KODE|KURSI|TOKEN"
            value={content}
            onChange={(e) => {
              setContent(e.target.value);
              clear("content");
            }}
            className={`${FIELD} font-mono ${errors.content ? INVALID : ""}`}
          />
          <FieldError message={errors.content} />
        </div>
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
