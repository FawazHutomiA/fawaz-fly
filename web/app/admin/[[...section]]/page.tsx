"use client";

import { usePathname } from "next/navigation";
import { FormEvent, Suspense, useCallback, useEffect, useRef, useState } from "react";
import { useAuth } from "@/components/Auth";
import Accounts from "@/components/ops/Accounts";
import Audit from "@/components/ops/Audit";
import Bookings from "@/components/ops/Bookings";
import Flights from "@/components/ops/Flights";
import OverviewPage from "@/components/ops/Overview";
import Verify from "@/components/ops/Verify";
import {
  ConfirmProvider,
  Icon,
  Skeleton,
  TableSkeleton,
  ToastProvider,
  useSlashToSearch,
  useToast,
} from "@/components/ops/ui";
import { FieldError, INVALID, useFieldErrors } from "@/components/FormErrors";
import PasswordInput from "@/components/PasswordInput";
import { api } from "@/lib/api";
import { BUTTON, FIELD, type Overview } from "@/lib/ops";

type Tab = "overview" | "requests" | "bookings" | "flights" | "verify" | "accounts" | "audit";

const TITLES: Record<Tab, [string, string]> = {
  overview: ["Ringkasan", "Kondisi operasional hari ini dan 14 hari ke depan."],
  requests: ["Pengajuan pembatalan", "Setujui atau tolak pembatalan yang diajukan penumpang."],
  bookings: ["Semua booking", "Booking yang dibuat lewat aplikasi."],
  flights: ["Penerbangan", "Okupansi kursi dan status delay per penerbangan."],
  verify: ["Verifikasi boarding pass", "Periksa keaslian boarding pass di gerbang."],
  accounts: ["Akun", "Semua akun penumpang dan petugas. Buat akun petugas atau nonaktifkan akun."],
  audit: ["Log audit", "Catatan semua perubahan yang dilakukan petugas."],
};

/** Alamat tiap menu: /admin, /admin/pembatalan, /admin/booking, dan seterusnya. */
const SLUGS: Record<Tab, string> = {
  overview: "",
  requests: "pembatalan",
  bookings: "booking",
  flights: "penerbangan",
  verify: "verifikasi",
  accounts: "akun",
  audit: "audit",
};
const ADMIN_ONLY: Tab[] = ["accounts", "audit"];

function tabFromPath(pathname: string): Tab | null {
  const slug = pathname.split("/")[2] ?? "";
  return (Object.keys(SLUGS) as Tab[]).find((t) => SLUGS[t] === slug) ?? null;
}

function pathOf(tab: Tab, query = "") {
  const path = SLUGS[tab] ? `/admin/${SLUGS[tab]}` : "/admin";
  return query ? `${path}?${query}` : path;
}

const REFRESH_MS = 30_000;

export default function Dashboard() {
  return (
    <ToastProvider>
      <ConfirmProvider>
        {/* useSearchParams (filter di URL) butuh batas Suspense. */}
        <Suspense fallback={<div className="min-h-dvh bg-slate-100" />}>
          <Panel />
        </Suspense>
      </ConfirmProvider>
    </ToastProvider>
  );
}

function Panel() {
  const { user, ready, logout } = useAuth();
  const { notify } = useToast();
  const [data, setData] = useState<Overview | null>(null);
  const pathname = usePathname();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(false);
  const [updated, setUpdated] = useState<number | null>(null);
  const [now, setNow] = useState(() => Date.now());
  const [collapsed, setCollapsed] = useState(false);
  const role = user?.role;
  const allowed = role === "staff" || role === "admin";
  const found = tabFromPath(pathname);
  const tab: Tab = found && (role === "admin" || !ADMIN_ONLY.includes(found)) ? found : "overview";
  // Ganti menu = ganti URL (bisa di-refresh, dibagikan, dan memakai tombol Kembali).
  // pushState tanpa memuat ulang halaman; Next.js menyelaraskan usePathname dengannya.
  const setTab = useCallback((next: Tab, query = "") => {
    window.history.pushState(null, "", pathOf(next, query));
  }, []);
  const busyRef = useRef(false);
  useSlashToSearch();

  const load = useCallback(() => {
    if (!allowed) return;
    setLoading(true);
    api<Overview>("/api/ops/overview")
      .then((d) => {
        setData(d);
        setError("");
        setUpdated(Date.now());
      })
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, [allowed]);

  useEffect(() => {
    setData(null); // jangan tampilkan data akun sebelumnya
    setError("");
    load();
  }, [load, user?.username]);

  // Muat ulang otomatis selama tab terlihat dan tidak ada aksi yang berjalan.
  useEffect(() => {
    if (!allowed) return;
    const timer = setInterval(() => {
      setNow(Date.now());
      if (!document.hidden && !busyRef.current) load();
    }, REFRESH_MS);
    const tick = setInterval(() => setNow(Date.now()), 5_000);
    return () => {
      clearInterval(timer);
      clearInterval(tick);
    };
  }, [allowed, load]);

  useEffect(() => {
    setCollapsed(localStorage.getItem("ops-sidebar") === "1");
  }, []);
  useEffect(() => {
    window.scrollTo({ top: 0 });
  }, [tab]);
  // Alamat yang tidak dikenal atau menu khusus admin untuk staf: rapikan ke /admin.
  useEffect(() => {
    if (ready && allowed && tabFromPath(pathname) !== tab) {
      window.history.replaceState(null, "", "/admin");
    }
  }, [ready, allowed, pathname, tab]);

  const toggleSidebar = () => {
    localStorage.setItem("ops-sidebar", collapsed ? "0" : "1");
    setCollapsed(!collapsed);
  };

  async function run(action: () => Promise<unknown>, done: string) {
    setBusy(true);
    busyRef.current = true;
    try {
      await action();
      notify(done);
      return true;
    } catch (e) {
      notify((e as Error).message, "error");
      return false;
    } finally {
      setBusy(false);
      busyRef.current = false;
      load();
    }
  }

  if (!ready) return <div className="min-h-dvh bg-slate-100" />;
  if (!allowed) return <Gate />;

  const open = data?.bookings.filter((b) => b.cancel_request?.status === "open").length ?? 0;
  const tabs: [Tab, string, number?][] = [
    ["overview", "Ringkasan"],
    ["requests", "Pembatalan", open],
    ["bookings", "Booking"],
    ["flights", "Penerbangan"],
    ["verify", "Verifikasi"],
    ...(role === "admin" ? ([["accounts", "Akun"], ["audit", "Audit"]] as [Tab, string][]) : []),
  ];
  const decide = (code: string, approve: boolean) =>
    run(() => api(`/api/ops/requests/${code}`, "POST", { approve }),
      approve ? `Pembatalan ${code} disetujui.` : `Pembatalan ${code} ditolak.`);
  const [title, subtitle] = TITLES[tab];
  const ago = updated ? Math.max(0, Math.round((now - updated) / 1000)) : null;
  const needsData = tab === "overview" || tab === "requests" || tab === "bookings" || tab === "flights";

  return (
    <div className="flex min-h-dvh flex-col bg-slate-100 md:flex-row">
      <aside
        className={`flex shrink-0 flex-col bg-navy text-slate-300 transition-[width] duration-200 md:sticky md:top-0 md:h-dvh ${
          collapsed ? "md:w-[76px]" : "md:w-64"
        }`}
      >
        <div className={`flex items-center gap-2 py-5 ${collapsed ? "px-5 md:flex-col md:px-0" : "px-5"}`}>
          <span className="grid h-9 w-9 shrink-0 place-items-center rounded-xl bg-gradient-to-br from-orange-400 to-pink-500 text-white">
            ✈
          </span>
          <div className={`min-w-0 flex-1 ${collapsed ? "md:hidden" : ""}`}>
            <p className="font-bold leading-tight text-white">Fawaz Fly</p>
            <p className="text-xs text-slate-400">Panel petugas</p>
          </div>
          <button
            type="button"
            onClick={toggleSidebar}
            aria-label={collapsed ? "Lebarkan menu" : "Ciutkan menu"}
            title={collapsed ? "Lebarkan menu" : "Ciutkan menu"}
            aria-expanded={!collapsed}
            className="hidden rounded-lg p-2 text-slate-400 transition hover:bg-white/10 hover:text-white md:block"
          >
            <Icon name="sidebar" className="h-[18px] w-[18px]" />
          </button>
        </div>
        <nav className="flex gap-1 overflow-x-auto px-3 pb-3 md:flex-1 md:flex-col md:overflow-visible">
          <p className={`hidden px-3 pb-1 pt-2 text-[11px] font-semibold uppercase tracking-wider text-slate-500 ${collapsed ? "" : "md:block"}`}>
            Menu
          </p>
          {tabs.map(([id, label, count]) => (
            <a
              key={id}
              href={pathOf(id)}
              title={collapsed ? label : undefined}
              aria-current={tab === id ? "page" : undefined}
              onClick={(e) => {
                if (e.metaKey || e.ctrlKey || e.shiftKey || e.button !== 0) return; // buka di tab baru
                e.preventDefault();
                setTab(id);
              }}
              className={
                "relative flex items-center gap-3 whitespace-nowrap rounded-xl px-3 py-2.5 text-sm font-medium transition " +
                (tab === id ? "bg-sky-700 text-white shadow-lg shadow-black/20" : "hover:bg-white/10 hover:text-white")
              }
            >
              <Icon name={id === "overview" ? "home" : id} />
              <span className={`flex-1 text-left ${collapsed ? "md:sr-only" : ""}`}>{label}</span>
              {!!count && (
                <span className={`rounded-full bg-amber-400 px-2 text-xs font-bold text-navy ${
                  collapsed ? "md:absolute md:-right-1 md:-top-1 md:px-1.5" : ""}`}>
                  {count}
                </span>
              )}
            </a>
          ))}
        </nav>
        <div className="hidden border-t border-white/10 p-3 md:block">
          <div className={`flex items-center gap-3 rounded-xl p-2 ${collapsed ? "justify-center" : ""}`}>
            <span className="grid h-9 w-9 shrink-0 place-items-center rounded-full bg-gradient-to-br from-sky-600 to-indigo-400 text-xs font-bold uppercase text-white">
              {user!.username.slice(0, 2)}
            </span>
            <div className={`min-w-0 ${collapsed ? "hidden" : ""}`}>
              <p className="truncate text-sm font-semibold text-white">{user!.username}</p>
              <p className="text-xs capitalize text-slate-400">{role}</p>
            </div>
          </div>
          <button type="button" onClick={() => logout()} title="Keluar"
            className={`mt-1 flex w-full items-center gap-3 rounded-xl px-3 py-2 text-sm hover:bg-white/10 hover:text-white ${collapsed ? "justify-center" : ""}`}>
            <Icon name="logout" />
            <span className={collapsed ? "sr-only" : ""}>Keluar</span>
          </button>
        </div>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-20 flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white/80 px-6 py-4 backdrop-blur">
          <div>
            <h1 className="text-xl font-bold">{title}</h1>
            <p className="text-sm text-slate-500">{subtitle}</p>
          </div>
          <div className="flex items-center gap-3">
            {needsData && (
              <span className="hidden items-center gap-2 text-xs text-slate-500 sm:flex" aria-live="polite">
                <span className={`h-2 w-2 rounded-full ${error ? "bg-red-500" : "animate-pulse bg-emerald-500"}`} />
                {error ? "Gagal memuat" : ago === null ? "Memuat…" : ago < 5 ? "Baru saja diperbarui" : `Diperbarui ${ago} dtk lalu`}
              </span>
            )}
            <button type="button" onClick={load} disabled={loading} className={`${BUTTON} flex items-center gap-2`}>
              <Icon name="refresh" className={`h-4 w-4 ${loading ? "animate-spin" : ""}`} />
              Muat ulang
            </button>
            <button type="button" onClick={() => logout()} className={`${BUTTON} md:hidden`}>
              Keluar
            </button>
          </div>
        </header>

        <main key={tab} className="animate-fade-in flex flex-col gap-6 p-6">
          {error && needsData && (
            <p role="alert" className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 text-sm text-red-700">
              {error}
            </p>
          )}
          {needsData && !data && !error && (tab === "overview" ? <OverviewSkeleton /> : <TableSkeleton />)}
          {data && tab === "overview" && <OverviewPage data={data} onGo={setTab} />}
          {data && (tab === "requests" || tab === "bookings") && (
            <Bookings bookings={data.bookings} requestsOnly={tab === "requests"} busy={busy} onDecide={decide} />
          )}
          {data && tab === "flights" && (
            <Flights
              flights={data.flights}
              canManage={role === "admin"}
              busy={busy}
              onDelay={(id, minutes, note) =>
                run(() => api(`/api/ops/flights/${id}/delay`, "POST", { minutes, note }),
                  minutes ? `Delay ${id.split("-")[0]} disimpan.` : `Delay ${id.split("-")[0]} dihapus.`)
              }
            />
          )}
          {tab === "verify" && <Verify />}
          {tab === "accounts" && role === "admin" && <Accounts me={user!.username} />}
          {tab === "audit" && role === "admin" && <Audit />}
        </main>
      </div>
    </div>
  );
}

function OverviewSkeleton() {
  return (
    <div className="flex flex-col gap-6" aria-label="Memuat">
      <div className="grid grid-cols-2 gap-4 xl:grid-cols-4">
        {[0, 1, 2, 3].map((i) => (
          <Skeleton key={i} className="h-32 rounded-2xl" />
        ))}
      </div>
      <div className="grid gap-6 xl:grid-cols-3">
        <Skeleton className="h-80 rounded-2xl xl:col-span-2" />
        <Skeleton className="h-80 rounded-2xl" />
      </div>
    </div>
  );
}

/** Layar masuk khusus petugas, terpisah dari dialog masuk penumpang. */
function Gate() {
  const { login } = useAuth();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const { errors, validate, clear } = useFieldErrors();

  async function attempt(action: () => Promise<unknown>) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    if (!validate(event.currentTarget)) return;
    attempt(() => login(username, password));
  }

  return (
    <div className="grid min-h-dvh md:grid-cols-2">
      <section className="hidden flex-col justify-between bg-navy p-10 text-white md:flex">
        <div className="flex items-center gap-2">
          <span className="grid h-9 w-9 place-items-center rounded-xl bg-gradient-to-br from-orange-400 to-pink-500">
            ✈
          </span>
          <span className="font-bold">Fawaz Fly</span>
        </div>
        <div>
          <h1 className="text-5xl font-extrabold leading-tight">
            Panel
            <br />
            petugas
          </h1>
          <p className="mt-4 max-w-sm text-slate-300">
            Kelola pembatalan, delay penerbangan, verifikasi boarding pass, dan akun petugas.
          </p>
        </div>
        <span />
      </section>

      <section className="flex items-center justify-center bg-slate-100 p-6">
        <div className="flex w-full max-w-sm flex-col gap-4 rounded-2xl bg-white p-6 shadow-xl shadow-indigo-200/50">
          <div>
            <h2 className="text-xl font-bold">Masuk</h2>
            <p className="text-sm text-slate-500">Khusus akun staf dan admin.</p>
          </div>
          <form onSubmit={submit} noValidate className="flex flex-col gap-3">
            <div className="flex flex-col gap-1">
              <input required name="username" minLength={3} maxLength={20} autoComplete="username" aria-label="Username"
                aria-invalid={!!errors.username} placeholder="Username" value={username}
                onChange={(e) => { setUsername(e.target.value); clear("username"); }}
                className={`${FIELD} ${errors.username ? INVALID : ""}`} />
              <FieldError message={errors.username} />
            </div>
            <div className="flex flex-col gap-1">
              <PasswordInput required name="password" minLength={8} maxLength={72} autoComplete="current-password"
                aria-label="Password" aria-invalid={!!errors.password} placeholder="Password" value={password}
                onChange={(e) => { setPassword(e.target.value); clear("password"); }}
                className={`${FIELD} ${errors.password ? INVALID : ""}`} />
              <FieldError message={errors.password} />
            </div>
            <button disabled={busy} className="rounded-lg bg-sky-700 px-4 py-2.5 font-semibold text-white shadow-lg shadow-indigo-300/50 hover:bg-sky-800 disabled:opacity-50">
              Masuk
            </button>
          </form>
          {error && (
            <p role="alert" className="text-sm text-red-600">
              {error}
            </p>
          )}
          <p className="text-xs text-slate-500">
            Akun petugas dibuat oleh admin. Penumpang masuk lewat halaman utama.
          </p>
        </div>
      </section>
    </div>
  );
}
