"use client";

import { createContext, FormEvent, useCallback, useContext, useEffect, useState } from "react";
import { api } from "@/lib/api";

export type User = { username: string; role: "passenger" | "viewer" | "staff" | "admin" };

type AuthState = {
  user: User | null;
  ready: boolean;
  openLogin: () => void;
  viewDemoDashboard: () => Promise<void>;
  logout: () => Promise<void>;
};

const AuthContext = createContext<AuthState | null>(null);

export function useAuth() {
  const state = useContext(AuthContext);
  if (!state) throw new Error("useAuth harus di dalam AuthProvider");
  return state;
}

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    api<{ user: User | null }>("/api/auth/me")
      .then((data) => setUser(data.user))
      .catch(() => {})
      .finally(() => setReady(true));
  }, []);

  const openLogin = useCallback(() => setOpen(true), []);
  const logout = useCallback(async () => {
    await api("/api/auth/logout", "POST");
    setUser(null);
  }, []);
  const viewDemoDashboard = useCallback(async () => {
    const data = await api<{ user: User }>("/api/auth/demo-viewer", "POST");
    setUser(data.user);
  }, []);

  return (
    <AuthContext.Provider value={{ user, ready, openLogin, viewDemoDashboard, logout }}>
      {children}
      {open && (
        <LoginDialog
          onClose={() => setOpen(false)}
          onSignedIn={(signedIn) => {
            setUser(signedIn);
            setOpen(false);
          }}
        />
      )}
    </AuthContext.Provider>
  );
}

/** Tombol Masuk, atau nama akun dan tombol Keluar. */
export function AccountButton({ onLogout }: { onLogout?: () => void }) {
  const { user, ready, openLogin, logout } = useAuth();
  const button = "rounded-full border border-slate-200 bg-white px-4 py-1.5 text-sm font-medium";
  if (!ready) return null;
  if (!user) {
    return (
      <button type="button" onClick={openLogin} className="rounded-full bg-sky-700 px-3 py-1 text-sm text-white">
        Masuk
      </button>
    );
  }
  return (
    <button
      type="button"
      onClick={() => logout().then(onLogout)}
      title={`Masuk sebagai ${user.username}`}
      className={button}
    >
      Keluar ({user.username})
    </button>
  );
}

const FIELD = "rounded-xl border border-slate-200 bg-slate-50 px-3 py-2";

function LoginDialog({ onClose, onSignedIn }: { onClose: () => void; onSignedIn: (u: User) => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function signIn(path: string, body?: unknown) {
    setBusy(true);
    setError("");
    try {
      const data = await api<{ user: User }>(path, "POST", body);
      onSignedIn(data.user);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    signIn(`/api/auth/${mode}`, { username, password });
  }

  return (
    <div className="fixed inset-0 z-20 flex items-center justify-center bg-black/50 p-4" onClick={onClose}>
      <section
        role="dialog"
        aria-modal="true"
        aria-label={mode === "login" ? "Masuk" : "Daftar"}
        className="flex w-full max-w-sm flex-col gap-3 rounded-2xl bg-white p-4"
        onClick={(e) => e.stopPropagation()}
      >
        <header className="flex items-center justify-between">
          <h2 className="text-lg font-semibold">{mode === "login" ? "Masuk" : "Daftar akun"}</h2>
          <button type="button" onClick={onClose} className="rounded-full border border-slate-200 bg-white px-4 py-1.5 text-sm font-medium">
            Tutup
          </button>
        </header>
        <button
          type="button"
          disabled={busy}
          onClick={() => signIn("/api/auth/demo")}
          className="rounded-xl bg-emerald-700 px-4 py-2 text-white disabled:opacity-50"
        >
          Coba dengan akun demo (sekali klik)
        </button>
        <p className="text-center text-xs text-slate-500">atau pakai akun sendiri</p>
        <form onSubmit={submit} className="flex flex-col gap-2">
          <input
            required
            minLength={3}
            maxLength={20}
            autoComplete="username"
            aria-label="Username"
            placeholder="Username (jangan pakai nama asli)"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            className={FIELD}
          />
          <input
            required
            type="password"
            minLength={8}
            maxLength={72}
            autoComplete={mode === "login" ? "current-password" : "new-password"}
            aria-label="Password"
            placeholder="Password (minimal 8 karakter)"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className={FIELD}
          />
          {error && (
            <p role="alert" className="text-sm text-red-600">
              {error}
            </p>
          )}
          <button disabled={busy} className="rounded-xl bg-sky-700 px-4 py-2 text-white disabled:opacity-50">
            {mode === "login" ? "Masuk" : "Daftar"}
          </button>
        </form>
        <button
          type="button"
          onClick={() => {
            setMode(mode === "login" ? "register" : "login");
            setError("");
          }}
          className="text-sm underline"
        >
          {mode === "login" ? "Belum punya akun? Daftar" : "Sudah punya akun? Masuk"}
        </button>
        <p className="text-xs text-slate-500">
          Demo portofolio: jangan memakai password yang Anda gunakan di layanan lain.
        </p>
      </section>
    </div>
  );
}
