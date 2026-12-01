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
};

export type TraceItem = {
  tool: string;
  arguments: Record<string, unknown>;
  result: { flights?: Flight[]; flight_id?: string; error?: string };
};

export type ChatMessage = {
  from: "user" | "bot";
  text: string;
  trace?: TraceItem[];
};

export const rupiah = (value: number) => "Rp" + value.toLocaleString("id-ID");
