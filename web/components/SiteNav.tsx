"use client";

import Link from "next/link";
import { AccountButton } from "@/components/Auth";

const LINKS = [
  { href: "/", label: "Chat" },
  { href: "/booking", label: "Cek booking" },
  { href: "/admin", label: "Dashboard petugas" },
];

/** Bar navigasi atas yang dipakai semua halaman. `extra` untuk tombol khusus halaman (mis. Chat baru). */
export default function SiteNav({
  current,
  onLogout,
  extra,
}: {
  current: string;
  onLogout?: () => void;
  extra?: React.ReactNode;
}) {
  return (
    <nav className="flex flex-wrap items-center justify-between gap-3 py-4 print:hidden">
      <Link href="/" className="flex items-center gap-2 text-lg font-bold">
        <span className="grid h-8 w-8 place-items-center rounded-full bg-gradient-to-br from-orange-400 to-pink-500 text-base text-white">
          ✈
        </span>
        Fawaz Fly
      </Link>
      <div className="flex flex-wrap items-center gap-1 text-sm font-medium">
        {LINKS.map((l) => (
          <Link
            key={l.href}
            href={l.href}
            aria-current={l.href === current ? "page" : undefined}
            className={
              "rounded-full px-3 py-1.5 hover:bg-white " +
              (l.href === current ? "bg-white text-sky-700 shadow-sm" : "")
            }
          >
            {l.label}
          </Link>
        ))}
        {extra}
        <AccountButton onLogout={onLogout} />
      </div>
    </nav>
  );
}
