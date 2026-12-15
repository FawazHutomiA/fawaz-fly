"use client";

import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { Suspense, useEffect, useRef, useState } from "react";
import { useAuth, type User } from "@/components/Auth";
import SiteNav from "@/components/SiteNav";
import { api } from "@/lib/api";

export default function VerifyPage() {
  return (
    <main className="mx-auto flex min-h-dvh max-w-3xl flex-col gap-6 px-4 pb-8">
      <SiteNav current="" />
      <Suspense fallback={<Card title="Memverifikasi…" />}>
        <VerifyEmail />
      </Suspense>
    </main>
  );
}

/** Buka link dari email: kirim token ke server, lalu langsung masuk jika berhasil. */
function VerifyEmail() {
  const token = useSearchParams().get("token") ?? "";
  const { signedIn } = useAuth();
  const [state, setState] = useState<"loading" | "done" | "failed">(token ? "loading" : "failed");
  const [message, setMessage] = useState(token ? "" : "Link verifikasi tidak lengkap.");
  const sent = useRef(false);

  useEffect(() => {
    if (!token || sent.current) return; // token sekali pakai: jangan dikirim dua kali
    sent.current = true;
    api<{ user: User }>("/api/auth/verify", "POST", { token })
      .then((data) => {
        signedIn(data.user);
        setState("done");
      })
      .catch((e: Error) => {
        setMessage(e.message);
        setState("failed");
      });
  }, [token, signedIn]);

  if (state === "loading") return <Card title="Memverifikasi email…" />;
  if (state === "done") {
    return (
      <Card title="Email terverifikasi">
        <p className="text-slate-500">Akun Anda sudah aktif dan Anda sudah masuk.</p>
        <Link href="/" className="self-start rounded-xl bg-sky-700 px-5 py-2 font-semibold text-white shadow-lg shadow-indigo-300/50">
          Mulai pesan penerbangan
        </Link>
      </Card>
    );
  }
  return (
    <Card title="Verifikasi gagal">
      <p className="text-slate-500">{message}</p>
      <p className="text-sm text-slate-500">
        Coba masuk dengan email dan password Anda, lalu pilih &quot;Kirim ulang email verifikasi&quot;.
      </p>
      <Link href="/" className="self-start rounded-xl border border-slate-200 bg-white px-5 py-2 font-semibold">
        Ke halaman utama
      </Link>
    </Card>
  );
}

function Card({ title, children }: { title: string; children?: React.ReactNode }) {
  return (
    <section className="ticket mt-6 flex flex-col gap-3 rounded-3xl bg-white p-8 shadow-xl shadow-indigo-200/60">
      <h1 className="text-3xl font-extrabold tracking-tight">{title}</h1>
      {children}
    </section>
  );
}
