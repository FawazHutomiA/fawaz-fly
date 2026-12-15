import type { Metadata } from "next";

// Panel petugas tidak ditautkan dari halaman pengguna dan tidak perlu muncul di mesin pencari.
export const metadata: Metadata = {
  title: "Fawaz Fly Ops",
  robots: { index: false, follow: false },
};

export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return children;
}
