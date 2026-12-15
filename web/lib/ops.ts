import type { Delay } from "@/lib/types";

export type OpsFlight = {
  flight_id: string;
  date: string;
  departs: string;
  origin: string;
  destination: string;
  taken: number;
  booked: number;
  capacity: number;
  delay: Delay | null;
};

export type OpsBooking = {
  code: string;
  flight_id: string;
  seats: string[];
  status: string;
  total: number;
  owner: string | null;
  passengers: string[];
  checked_in: boolean;
  cancel_request: { status: "open" | "approved" | "rejected"; reason: string | null } | null;
};

export type Overview = { flights: OpsFlight[]; bookings: OpsBooking[] };

export type Account = {
  username: string;
  role: "passenger" | "staff" | "admin";
  disabled: boolean;
  verified: boolean;
  created: string;
};

export const ROLE_LABEL: Record<Account["role"], string> = { admin: "Admin", staff: "Staf", passenger: "Penumpang" };

export type AuditEntry = {
  created: string;
  actor: string;
  action: string;
  target: string;
  detail: string;
};

/** Gaya bersama panel petugas (CMS): kartu putih, tabel bergaris tipis, aksen biru royal. */
export const CARD = "rounded-2xl border border-slate-200 bg-white p-5 shadow-sm";
export const FIELD =
  "rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm outline-none focus:border-sky-700 focus:bg-white";
export const BUTTON =
  "whitespace-nowrap rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-sm font-medium hover:border-sky-700 hover:text-sky-700 disabled:opacity-50";
export const PRIMARY =
  "whitespace-nowrap rounded-lg bg-sky-700 px-3 py-1.5 text-sm font-semibold text-white shadow-sm hover:bg-sky-800 disabled:opacity-50";
export const DANGER =
  "whitespace-nowrap rounded-lg border border-red-200 bg-white px-3 py-1.5 text-sm font-medium text-red-700 hover:bg-red-50 disabled:opacity-50";

export const TABLE_WRAP = "overflow-x-auto rounded-2xl border border-slate-200 bg-white shadow-sm";
export const TABLE = "w-full min-w-[640px] text-left text-sm";
export const TH = "bg-slate-50 px-4 py-3 text-xs font-semibold uppercase tracking-wide text-slate-500";
export const TD = "border-t border-slate-100 px-4 py-3 align-top";

const BADGES: Record<string, string> = {
  paid: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  held: "bg-amber-50 text-amber-700 ring-amber-200",
  cancelled: "bg-slate-100 text-slate-500 ring-slate-200",
  open: "bg-amber-50 text-amber-700 ring-amber-200",
  approved: "bg-emerald-50 text-emerald-700 ring-emerald-200",
  rejected: "bg-red-50 text-red-700 ring-red-200",
  admin: "bg-indigo-50 text-sky-700 ring-indigo-200",
  staff: "bg-cyan-50 text-cyan-700 ring-cyan-200",
  passenger: "bg-slate-100 text-slate-600 ring-slate-200",
};

/** Kelas label status kecil berwarna, mis. lunas hijau dan ditahan kuning. */
export function badge(value: string) {
  return `inline-flex rounded-full px-2 py-0.5 text-xs font-semibold ring-1 ${
    BADGES[value] ?? "bg-slate-100 text-slate-600 ring-slate-200"
  }`;
}

export const STATUS_LABEL: Record<string, string> = {
  paid: "Lunas",
  held: "Ditahan",
  cancelled: "Batal",
  open: "Menunggu",
  approved: "Disetujui",
  rejected: "Ditolak",
};
