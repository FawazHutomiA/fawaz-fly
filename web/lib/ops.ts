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
  "rounded-xl border border-slate-200 bg-white p-3";
export const FIELD =
  "rounded-lg border border-slate-200 bg-slate-50 px-2 py-1 text-sm";
export const BUTTON = "rounded-full border border-slate-200 bg-white px-4 py-1.5 text-sm font-medium disabled:opacity-50";
