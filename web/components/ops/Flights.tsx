import { CARD, type OpsFlight } from "@/lib/ops";

export default function Flights({ flights }: { flights: OpsFlight[] }) {
  return (
    <ul className="flex flex-col gap-2">
      {flights.map((f) => {
        const percent = Math.round((f.taken / f.capacity) * 100);
        return (
          <li key={f.flight_id} className={CARD}>
            <p className="font-semibold">
              {f.flight_id.split("-")[0]} · {f.origin} → {f.destination} · {f.date} {f.departs}
            </p>
            <p className="text-sm text-slate-500">
              {f.taken}/{f.capacity} kursi terisi ({percent}%), {f.booked} dari booking aplikasi
            </p>
            <div className="mt-1 h-2 rounded bg-slate-200 dark:bg-slate-700" aria-hidden>
              <div className="h-2 rounded bg-sky-600" style={{ width: `${percent}%` }} />
            </div>
          </li>
        );
      })}
    </ul>
  );
}
