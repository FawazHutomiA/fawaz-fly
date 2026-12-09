import type { Metadata } from "next";
import { AuthProvider } from "@/components/Auth";
import "./globals.css";

export const metadata: Metadata = {
  title: "Fawaz Fly",
  description: "Demo portofolio asisten maskapai fiktif berbasis AI agent",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="id">
      <body className="text-navy antialiased">
        <AuthProvider>{children}</AuthProvider>
      </body>
    </html>
  );
}
