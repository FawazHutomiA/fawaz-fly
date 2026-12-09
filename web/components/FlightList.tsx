import { rupiah, type Flight } from "@/lib/types";

export default function FlightList({
  flights,
  onShowSeats,
}: {
  flights: Flight[];
  onShowSeats: (flightId: string) => void;
}) {
  return (
    <ul className="flex flex-col gap-2">
      {flights.map((f) => (
        <li
          key={f.flight_id}
          className="ticket flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-slate-200 bg-white p-4 shadow-md shadow-indigo-100"
        >
          <div>
            <p className="font-semibold">
              {f.code} · {f.origin} → {f.destination}
            </p>
            <p className="text-sm text-slate-500">
              {f.date} · {f.departs}–{f.arrives} (waktu setempat)
              {f.available && ` · ${f.available.economy + f.available.business} kursi`}
            </p>
            {!!f.delay_minutes && (
              <p className="text-sm text-amber-600">⏱️ Terlambat {f.delay_minutes} menit</p>
            )}
          </div>
          <div className="flex items-center gap-3">
            {f.price_from !== undefined && <span className="font-semibold">{rupiah(f.price_from)}</span>}
            <button
              type="button"
              onClick={() => onShowSeats(f.flight_id)}
              className="rounded-xl bg-sky-700 px-4 py-2 text-sm font-semibold text-white shadow-lg shadow-indigo-300/50 hover:bg-sky-800"
            >
              Lihat kursi
            </button>
          </div>
        </li>
      ))}
    </ul>
  );
}
