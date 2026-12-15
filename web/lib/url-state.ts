"use client";

import { useSearchParams } from "next/navigation";
import { useCallback } from "react";

/*
 * Filter yang disimpan di query string URL, mis. /admin/penerbangan?q=cgk&status=delay.
 * Halaman bisa di-refresh, dibagikan, atau di-bookmark tanpa kehilangan filternya.
 * Nilai bawaan tidak ditulis ke URL agar alamat tetap pendek.
 *
 * Perubahan memakai history.replaceState (bukan push) supaya mengetik di kolom cari tidak
 * memenuhi riwayat tombol Kembali. Next.js menyelaraskan useSearchParams dengan perubahan ini.
 */

function write(changes: Record<string, string | null>) {
  const url = new URL(window.location.href);
  for (const [key, value] of Object.entries(changes)) {
    if (value) url.searchParams.set(key, value);
    else url.searchParams.delete(key);
  }
  window.history.replaceState(null, "", url.pathname + url.search);
}

/** Satu nilai teks di URL. */
export function useQueryState(key: string, fallback = ""): [string, (value: string) => void] {
  const value = useSearchParams().get(key) ?? fallback;
  const set = useCallback((next: string) => write({ [key]: next === fallback ? null : next }), [key, fallback]);
  return [value, set];
}

/** Satu pilihan dari daftar tetap; nilai di URL yang tidak dikenal dianggap bawaan. */
export function useQueryChoice<T extends string>(key: string, choices: readonly T[], fallback: T): [T, (value: T) => void] {
  const [raw, set] = useQueryState(key, fallback);
  const value = (choices as readonly string[]).includes(raw) ? (raw as T) : fallback;
  return [value, set as (value: T) => void];
}

export type SortState<K extends string> = { key: K; dir: "asc" | "desc" };

/** Urutan tabel sebagai ?sort=kolom (naik) atau ?sort=-kolom (turun). */
export function useQuerySort<K extends string>(keys: readonly K[], fallback: SortState<K>): [SortState<K>, (s: SortState<K>) => void] {
  const raw = useSearchParams().get("sort") ?? "";
  const key = raw.replace(/^-/, "") as K;
  const value: SortState<K> = keys.includes(key) ? { key, dir: raw.startsWith("-") ? "desc" : "asc" } : fallback;
  const set = useCallback(
    (s: SortState<K>) => {
      const same = s.key === fallback.key && s.dir === fallback.dir;
      write({ sort: same ? null : `${s.dir === "desc" ? "-" : ""}${s.key}` });
    },
    [fallback.key, fallback.dir],
  );
  return [value, set];
}

/** Rentang tanggal sebagai ?from=YYYY-MM-DD&to=YYYY-MM-DD. */
export function useQueryRange(): [{ from: string; to: string } | null, (r: { from: string; to: string } | null) => void] {
  const params = useSearchParams();
  const valid = (d: string | null) => (d && /^\d{4}-\d{2}-\d{2}$/.test(d) ? d : null);
  const from = valid(params.get("from"));
  const to = valid(params.get("to")) ?? from;
  const value = from && to ? (from <= to ? { from, to } : { from: to, to: from }) : null;
  const set = useCallback((r: { from: string; to: string } | null) => write({ from: r?.from ?? null, to: r?.to ?? null }), []);
  return [value, set];
}
