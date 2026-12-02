export type Flight = {
  flight_id: string;
  code: string;
  origin: string;
  destination: string;
  date: string;
  departs: string;
  arrives: string;
  price_from?: number;
  available?: { economy: number; business: number };
};

export type Seat = {
  seat: string;
  cabin: "economy" | "business";
  position: "window" | "middle" | "aisle";
  exit_row: boolean;
  price: number;
  available: boolean;
  mine: boolean;
};

export type Booking = {
  code: string;
  flight_id: string;
  flight_code: string;
  origin: string;
  destination: string;
  date: string;
  departs: string;
  arrives: string;
  seats: string[];
  exit_row_seats: string[];
  status: "held" | "paid" | "expired" | "cancelled";
  total: number;
  hold_expires: string;
  passengers: Record<string, string>;
  pending_change: { old_seat: string; new_seat: string; extra: number; exit_row: boolean } | null;
  cancel_request: { status: "open" | "approved" | "rejected"; reason: string } | null;
};

export type TraceItem = {
  tool: string;
  arguments: Record<string, unknown>;
  result: { flights?: Flight[]; flight_id?: string; error?: string };
};

export type Source = { number: number; source_id: string; title: string; text: string };

export type ChatMessage = {
  from: "user" | "bot";
  text: string;
  trace?: TraceItem[];
  sources?: Source[];
};

export const rupiah = (value: number) => "Rp" + value.toLocaleString("id-ID");
