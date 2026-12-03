"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { AccountButton, useAuth } from "@/components/Auth";
import Accounts from "@/components/ops/Accounts";
import Audit from "@/components/ops/Audit";
import Bookings from "@/components/ops/Bookings";
import Flights from "@/components/ops/Flights";
import Verify from "@/components/ops/Verify";
import { api } from "@/lib/api";
import { BUTTON, type Overview } from "@/lib/ops";

type Tab = "requests" | "bookings" | "flights" | "verify" | "accounts" | "audit";

export default function Dashboard() {
  const { user, ready, openLogin, viewDemoDashboard } = useAuth();
  const [data, setData] = useState<Overview | null>(null);
  const [tab, setTab] = useState<Tab>("requests");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const role = user?.role;
  const allowed = role === "viewer" || role === "staff" || role === "admin";

  const load = useCallback(() => {
    if (!allowed) return;
    api<Overview>("/api/ops/overview")
      .then(setData)
      .catch((e: Error) => setError(e.message));
  }, [allowed]);

  useEffect(() => {
    setData(null); // jangan tampilkan data akun sebelumnya
    setError("");
    setTab("requests");
    load();
  }, [load, user?.username]);

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
      load();
    }
  }

  const requests = data?.bookings.filter((b) => b.cancel_request?.status === "open") ?? [];
  const tabs: [Tab, string][] = [
    ["requests", `Pembatalan (${requests.length})`],
    ["bookings", "Booking"],
    ["flights", "Penerbangan"],
    ...(role === "staff" || role === "admin" ? ([["verify", "Verifikasi"]] as [Tab, string][]) : []),
    ...(role === "admin" ? ([["accounts", "Akun"], ["audit", "Audit"]] as [Tab, string][]) : []),
  ];
  const decide = (code: string, approve: boolean) =>
    run(() => api(`/api/ops/requests/${code}`, "POST", { approve }));

  return (
    <main className="mx-auto flex max-w-3xl flex-col gap-3 p-4">
      <header className="flex flex-wrap items-center justify-between gap-3">
        <h1 className="text-xl font-bold">✈️ Dashboard petugas</h1>
        <div className="flex gap-2">
          <Link href="/" className={BUTTON}>
            Chat
          </Link>
          <AccountButton />
        </div>
      </header>

      {ready && !allowed && (
        <div className="flex flex-col items-start gap-2">
          <p className="text-sm">
            {user ? "Akun penumpang tidak punya akses ke dashboard." : "Khusus petugas."}
          </p>
          <button type="button" disabled={busy} onClick={() => run(viewDemoDashboard)} className={BUTTON}>
            Lihat dashboard demo (hanya baca)
          </button>
          {!user && (
            <button type="button" onClick={openLogin} className={BUTTON}>
              Masuk sebagai petugas
            </button>
          )}
        </div>
      )}
      {role === "viewer" && (
        <p className="text-sm text-amber-600">Mode demo hanya baca: nama dan kode disamarkan.</p>
      )}
      {error && (
        <p role="alert" className="text-sm text-red-600">
          {error}
        </p>
      )}

      {allowed && (
        <>
          <nav className="flex flex-wrap gap-2">
            {tabs.map(([id, label]) => (
              <button
                key={id}
                type="button"
                aria-pressed={tab === id}
                onClick={() => setTab(id)}
                className={`${BUTTON} ${tab === id ? "bg-sky-700 text-white" : ""}`}
              >
                {label}
              </button>
            ))}
            <button type="button" onClick={load} className={BUTTON}>
              Muat ulang
            </button>
          </nav>
          {!data && !error && <p className="text-sm">Memuat…</p>}
          {data && (tab === "requests" || tab === "bookings") && (
            <Bookings
              bookings={tab === "requests" ? requests : data.bookings}
              canDecide={!data.readonly}
              busy={busy}
              onDecide={decide}
            />
          )}
          {data && tab === "flights" && (
            <Flights
              flights={data.flights}
              canManage={role === "admin"}
              busy={busy}
              onDelay={(id, minutes, note) =>
                run(() => api(`/api/ops/flights/${id}/delay`, "POST", { minutes, note }))
              }
            />
          )}
          {tab === "verify" && (role === "staff" || role === "admin") && <Verify />}
          {tab === "accounts" && role === "admin" && <Accounts me={user!.username} />}
          {tab === "audit" && role === "admin" && <Audit />}
        </>
      )}
    </main>
  );
}
