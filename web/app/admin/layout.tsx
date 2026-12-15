import type { Metadata } from "next";
import { AuthProvider } from "@/components/Auth";

// Panel petugas tidak ditautkan dari halaman pengguna dan tidak perlu muncul di mesin pencari.
export const metadata: Metadata = {
  title: "Fawaz Fly Ops",
  robots: { index: false, follow: false },
};

// Sesi panel terpisah dari sesi penumpang di situs: keduanya bisa aktif bersamaan.
export default function AdminLayout({ children }: { children: React.ReactNode }) {
  return <AuthProvider scope="ops">{children}</AuthProvider>;
}
