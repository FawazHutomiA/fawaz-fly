"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";

/* Komponen kecil panel petugas: ikon, notifikasi (toast), dialog konfirmasi, panel samping,
   kerangka muat (skeleton), kolom cari, chip filter, dan judul kolom yang bisa diurutkan. */

const ICON_PATHS = {
  home: "M3 11l9-7 9 7v9a1 1 0 0 1-1 1h-5v-6H9v6H4a1 1 0 0 1-1-1z",
  requests: "M3 13h4l2 3h6l2-3h4M3 13l2-8h14l2 8v6H3z",
  bookings: "M4 7h16v3a2 2 0 0 0 0 4v3H4v-3a2 2 0 0 0 0-4zM14 7v10",
  flights: "M2 16l20-6L2 4l3 6zM5 10h17",
  verify: "M4 4h6v6H4zM14 4h6v6h-6zM4 14h6v6H4zM14 14h2v2h-2zM18 18h2v2h-2z",
  accounts: "M16 20v-2a4 4 0 0 0-8 0v2M12 4a4 4 0 1 1 0 8a4 4 0 1 1 0-8z",
  audit: "M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01",
  refresh: "M4 4v6h6M20 20v-6h-6M5.5 9A7 7 0 0 1 18 7.5L20 10M18.5 15A7 7 0 0 1 6 16.5L4 14",
  logout: "M15 4h4v16h-4M10 8l-4 4 4 4M6 12h10",
  search: "M11 4a7 7 0 1 1 0 14a7 7 0 1 1 0-14zM20 20l-4-4",
  close: "M6 6l12 12M18 6L6 18",
  check: "M5 12l5 5L20 7",
  alert: "M12 8v5M12 16h.01M10.3 3.9L2.5 18a2 2 0 0 0 1.7 3h15.6a2 2 0 0 0 1.7-3L13.7 3.9a2 2 0 0 0-3.4 0z",
  clock: "M12 3a9 9 0 1 1 0 18a9 9 0 1 1 0-18zM12 7v5l3 2",
  seat: "M6 4v9a2 2 0 0 0 2 2h8M6 13h10l2 7M9 15l-2 5",
  collapse: "M15 6l-6 6 6 6",
  expand: "M9 6l6 6-6 6",
  sortUp: "M8 15l4-4 4 4",
  sortDown: "M8 9l4 4 4-4",
  sort: "M8 10l4-4 4 4M8 14l4 4 4-4",
  calendar: "M4 6h16v14H4zM4 10h16M8 3v4M16 3v4",
  sidebar: "M4 4h16v16H4zM9 4v16",
  inbox: "M4 4h16v10h-5l-2 3h-2l-2-3H4zM4 14v6h16v-6",
} as const;

export type IconName = keyof typeof ICON_PATHS;

export function Icon({ name, className = "h-5 w-5" }: { name: IconName; className?: string }) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={1.8} strokeLinecap="round"
      strokeLinejoin="round" className={`shrink-0 ${className}`} aria-hidden>
      <path d={ICON_PATHS[name]} />
    </svg>
  );
}

/* ---------- Toast ---------- */

type Toast = { id: number; kind: "success" | "error"; text: string };
type ToastApi = { notify: (text: string, kind?: Toast["kind"]) => void };
const ToastContext = createContext<ToastApi>({ notify: () => {} });

export function useToast() {
  return useContext(ToastContext);
}

export function ToastProvider({ children }: { children: React.ReactNode }) {
  const [toasts, setToasts] = useState<Toast[]>([]);
  const nextId = useRef(1);

  const notify = useCallback((text: string, kind: Toast["kind"] = "success") => {
    const id = nextId.current++;
    setToasts((list) => [...list, { id, kind, text }]);
    setTimeout(() => setToasts((list) => list.filter((t) => t.id !== id)), 4000);
  }, []);

  return (
    <ToastContext.Provider value={{ notify }}>
      {children}
      <div className="pointer-events-none fixed bottom-4 right-4 z-50 flex w-80 flex-col gap-2" aria-live="polite">
        {toasts.map((t) => (
          <div
            key={t.id}
            role={t.kind === "error" ? "alert" : "status"}
            className="animate-toast-in pointer-events-auto flex items-start gap-3 rounded-xl border border-slate-200 bg-white p-3 text-sm shadow-xl shadow-slate-300/50"
          >
            <span
              className={`grid h-6 w-6 place-items-center rounded-full ${
                t.kind === "error" ? "bg-red-50 text-red-600" : "bg-emerald-50 text-emerald-600"
              }`}
            >
              <Icon name={t.kind === "error" ? "alert" : "check"} className="h-4 w-4" />
            </span>
            <p className="flex-1 pt-0.5">{t.text}</p>
            <button
              type="button"
              aria-label="Tutup notifikasi"
              onClick={() => setToasts((list) => list.filter((x) => x.id !== t.id))}
              className="text-slate-400 hover:text-slate-700"
            >
              <Icon name="close" className="h-4 w-4" />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  );
}

/* ---------- Dialog konfirmasi ---------- */

type ConfirmOptions = { title: string; body?: string; confirm: string; danger?: boolean };
type ConfirmState = ConfirmOptions & { resolve: (ok: boolean) => void };
const ConfirmContext = createContext<(options: ConfirmOptions) => Promise<boolean>>(async () => true);

export function useConfirm() {
  return useContext(ConfirmContext);
}

export function ConfirmProvider({ children }: { children: React.ReactNode }) {
  const [state, setState] = useState<ConfirmState | null>(null);
  const ask = useCallback(
    (options: ConfirmOptions) => new Promise<boolean>((resolve) => setState({ ...options, resolve })),
    [],
  );
  const close = (ok: boolean) => {
    state?.resolve(ok);
    setState(null);
  };

  useEffect(() => {
    if (!state) return;
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && close(false);
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  return (
    <ConfirmContext.Provider value={ask}>
      {children}
      {state && (
        <div className="animate-fade-in fixed inset-0 z-40 grid place-items-center bg-navy/40 p-4 backdrop-blur-sm" onClick={() => close(false)}>
          <section
            role="alertdialog"
            aria-modal="true"
            aria-label={state.title}
            onClick={(e) => e.stopPropagation()}
            className="animate-pop-in w-full max-w-sm rounded-2xl bg-white p-6 shadow-2xl"
          >
            <span className={`grid h-10 w-10 place-items-center rounded-full ${state.danger ? "bg-red-50 text-red-600" : "bg-indigo-50 text-sky-700"}`}>
              <Icon name={state.danger ? "alert" : "check"} />
            </span>
            <h2 className="mt-4 text-lg font-bold">{state.title}</h2>
            {state.body && <p className="mt-1 text-sm text-slate-500">{state.body}</p>}
            <div className="mt-6 flex justify-end gap-2">
              <button type="button" onClick={() => close(false)} className="rounded-lg border border-slate-200 px-4 py-2 text-sm font-medium hover:bg-slate-50">
                Batal
              </button>
              <button
                type="button"
                autoFocus
                onClick={() => close(true)}
                className={`rounded-lg px-4 py-2 text-sm font-semibold text-white ${state.danger ? "bg-red-600 hover:bg-red-700" : "bg-sky-700 hover:bg-sky-800"}`}
              >
                {state.confirm}
              </button>
            </div>
          </section>
        </div>
      )}
    </ConfirmContext.Provider>
  );
}

/* ---------- Panel samping ---------- */

export function Drawer({
  title,
  subtitle,
  onClose,
  children,
}: {
  title: string;
  subtitle?: string;
  onClose: () => void;
  children: React.ReactNode;
}) {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [onClose]);

  return (
    <div className="animate-fade-in fixed inset-0 z-30 bg-navy/30 backdrop-blur-[2px]" onClick={onClose}>
      <aside
        role="dialog"
        aria-modal="true"
        aria-label={title}
        onClick={(e) => e.stopPropagation()}
        className="animate-slide-in absolute inset-y-0 right-0 flex w-full max-w-md flex-col bg-white shadow-2xl"
      >
        <header className="flex items-start justify-between gap-3 border-b border-slate-200 px-6 py-5">
          <div>
            <h2 className="text-lg font-bold">{title}</h2>
            {subtitle && <p className="text-sm text-slate-500">{subtitle}</p>}
          </div>
          <button type="button" aria-label="Tutup" onClick={onClose} className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700">
            <Icon name="close" />
          </button>
        </header>
        <div className="flex-1 overflow-y-auto px-6 py-5">{children}</div>
      </aside>
    </div>
  );
}

/* ---------- Kerangka muat dan keadaan kosong ---------- */

export function Skeleton({ className = "" }: { className?: string }) {
  return <div className={`animate-pulse rounded-lg bg-slate-200/70 ${className}`} />;
}

export function TableSkeleton({ rows = 5 }: { rows?: number }) {
  return (
    <div className="flex flex-col gap-3 rounded-2xl border border-slate-200 bg-white p-5 shadow-sm" aria-label="Memuat">
      <Skeleton className="h-4 w-1/3" />
      {Array.from({ length: rows }, (_, i) => (
        <Skeleton key={i} className="h-9 w-full" />
      ))}
    </div>
  );
}

export function EmptyState({ title, body }: { title: string; body?: string }) {
  return (
    <div className="flex flex-col items-center gap-2 rounded-2xl border border-dashed border-slate-300 bg-white px-6 py-12 text-center">
      <span className="grid h-12 w-12 place-items-center rounded-full bg-slate-100 text-slate-400">
        <Icon name="inbox" className="h-6 w-6" />
      </span>
      <p className="font-semibold">{title}</p>
      {body && <p className="max-w-sm text-sm text-slate-500">{body}</p>}
    </div>
  );
}

/* ---------- Bilah alat tabel ---------- */

export function SearchInput({
  value,
  onChange,
  placeholder,
}: {
  value: string;
  onChange: (value: string) => void;
  placeholder: string;
}) {
  return (
    <label className="flex min-w-52 flex-1 items-center gap-2 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm shadow-sm focus-within:border-sky-700 focus-within:ring-2 focus-within:ring-indigo-100 sm:max-w-xs">
      <Icon name="search" className="h-4 w-4 text-slate-400" />
      <input
        data-search
        type="search"
        aria-label={placeholder}
        placeholder={placeholder}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="min-w-0 flex-1 bg-transparent outline-none placeholder:text-slate-400"
      />
      <kbd className="hidden rounded border border-slate-200 px-1.5 text-[10px] text-slate-400 sm:block">/</kbd>
    </label>
  );
}

export function Chips<T extends string>({
  options,
  value,
  onChange,
}: {
  options: { id: T; label: string; count?: number }[];
  value: T;
  onChange: (value: T) => void;
}) {
  return (
    <div role="tablist" className="flex flex-wrap gap-1 rounded-xl bg-slate-200/60 p-1">
      {options.map((o) => (
        <button
          key={o.id}
          type="button"
          role="tab"
          aria-selected={value === o.id}
          onClick={() => onChange(o.id)}
          className={
            "flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-sm font-medium transition " +
            (value === o.id ? "bg-white text-navy shadow-sm" : "text-slate-500 hover:text-navy")
          }
        >
          {o.label}
          {o.count !== undefined && (
            <span className={`rounded-full px-1.5 text-xs ${value === o.id ? "bg-indigo-50 text-sky-700" : "bg-slate-300/60"}`}>
              {o.count}
            </span>
          )}
        </button>
      ))}
    </div>
  );
}

export type Sort<K extends string> = { key: K; dir: "asc" | "desc" };

export function SortHeader<K extends string>({
  label,
  column,
  sort,
  onSort,
  className,
}: {
  label: string;
  column: K;
  sort: Sort<K>;
  onSort: (sort: Sort<K>) => void;
  className: string;
}) {
  const active = sort.key === column;
  return (
    <th className={className} aria-sort={active ? (sort.dir === "asc" ? "ascending" : "descending") : "none"}>
      <button
        type="button"
        onClick={() => onSort({ key: column, dir: active && sort.dir === "asc" ? "desc" : "asc" })}
        className={`flex items-center gap-1 uppercase tracking-wide hover:text-navy ${active ? "text-navy" : ""}`}
      >
        {label}
        <Icon name={active ? (sort.dir === "asc" ? "sortUp" : "sortDown") : "sort"} className="h-3.5 w-3.5" />
      </button>
    </th>
  );
}

/** Bandingkan dua nilai untuk pengurutan tabel. */
export function compare(a: string | number, b: string | number, dir: "asc" | "desc") {
  const result = typeof a === "number" && typeof b === "number" ? a - b : String(a).localeCompare(String(b));
  return dir === "asc" ? result : -result;
}

/** Tekan "/" untuk fokus ke kolom cari pertama di halaman. */
export function useSlashToSearch() {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const target = e.target as HTMLElement;
      if (e.key !== "/" || ["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) return;
      const search = document.querySelector<HTMLInputElement>("input[data-search]");
      if (search) {
        e.preventDefault();
        search.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);
}
