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

export type Overview = { flights: OpsFlight[]; bookings: OpsBooking[]; readonly: boolean };

export type Account = { username: string; role: string; disabled: boolean };

export type AuditEntry = {
  created: string;
  actor: string;
  action: string;
  target: string;
  detail: string;
};

export const CARD =
  "rounded-xl border border-slate-200 bg-white p-3 dark:border-slate-800 dark:bg-slate-900";
export const FIELD =
  "rounded-lg border border-slate-300 bg-transparent px-2 py-1 text-sm dark:border-slate-700";
export const BUTTON = "rounded-lg border px-3 py-1.5 text-sm disabled:opacity-50";
