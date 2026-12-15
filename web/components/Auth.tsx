"use client";

import { createContext, FormEvent, useCallback, useContext, useEffect, useState } from "react";
import { FieldError, INVALID, useFieldErrors } from "@/components/FormErrors";
import PasswordInput from "@/components/PasswordInput";
import { api, ApiError } from "@/lib/api";

export type User = { username: string; role: "passenger" | "staff" | "admin" };

type AuthState = {
  user: User | null;
  ready: boolean;
  openLogin: () => void;
  signedIn: (user: User) => void;
  login: (username: string, password: string) => Promise<User>;
  logout: () => Promise<void>;
};

const AuthContext = createContext<AuthState | null>(null);

export function useAuth() {
  const state = useContext(AuthContext);
  if (!state) throw new Error("useAuth harus di dalam AuthProvider");
  return state;
}

/**
 * Sesi login. Situs penumpang ("site") dan panel petugas ("ops") memakai sesi terpisah
 * (cookie berbeda di server), jadi keduanya bisa aktif bersamaan dan keluar dari satu sisi
 * tidak mengeluarkan sisi lainnya. Panel petugas membungkus halamannya dengan scope="ops".
 */
export function AuthProvider({ children, scope = "site" }: { children: React.ReactNode; scope?: "site" | "ops" }) {
  const [user, setUser] = useState<User | null>(null);
  const [ready, setReady] = useState(false);
  const [open, setOpen] = useState(false);
  const base = scope === "ops" ? "/api/ops" : "/api/auth";

  useEffect(() => {
    api<{ user: User | null }>(`${base}/me`)
      .then((data) => setUser(data.user))
      .catch(() => {})
      .finally(() => setReady(true));
  }, [base]);

  const openLogin = useCallback(() => setOpen(true), []);
  const logout = useCallback(async () => {
    await api(`${base}/logout`, "POST");
    setUser(null);
  }, [base]);
  const login = useCallback(async (username: string, password: string) => {
    const data = await api<{ user: User }>(`${base}/login`, "POST", { username, password });
    setUser(data.user);
    return data.user;
  }, [base]);

  return (
    <AuthContext.Provider value={{ user, ready, openLogin, signedIn: setUser, login, logout }}>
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
const LINK = "text-sm font-medium text-sky-700 underline";

function LoginDialog({ onClose, onSignedIn }: { onClose: () => void; onSignedIn: (u: User) => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const [error, setError] = useState("");
  const [unverified, setUnverified] = useState(false);
  const [sentTo, setSentTo] = useState("");
  const [busy, setBusy] = useState(false);
  const { errors, validate, clear, reset } = useFieldErrors();

  async function attempt(action: () => Promise<void>) {
    setBusy(true);
    setError("");
    try {
      await action();
    } catch (e) {
      setError((e as Error).message);
      setUnverified(e instanceof ApiError && e.status === 403);
    } finally {
      setBusy(false);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    setUnverified(false);
    setError("");
    const mismatch = mode === "register" && confirm !== "" && password !== confirm;
    if (!validate(event.currentTarget, { confirm: mismatch && "Konfirmasi password tidak sama." })) return;
    attempt(async () => {
      if (mode === "register") {
        const data = await api<{ email: string }>("/api/auth/register", "POST", { email, password });
        setSentTo(data.email);
      } else {
        const data = await api<{ user: User }>("/api/auth/login", "POST", { username: email, password });
        onSignedIn(data.user);
      }
    });
  }

  function resend() {
    attempt(async () => {
      const data = await api<{ email: string }>("/api/auth/resend", "POST", { username: email, password });
      setUnverified(false);
      setSentTo(data.email);
    });
  }

  function switchMode(next: "login" | "register") {
    setMode(next);
    setConfirm("");
    reset();
    setError("");
    setUnverified(false);
    setSentTo("");
  }

  return (
    <div className="fixed inset-0 z-20 flex items-center justify-center bg-black/50 p-4" onClick={onClose}>
      <section
        role="dialog"
        aria-modal="true"
        aria-label={mode === "login" ? "Masuk" : "Daftar"}
        className="flex w-full max-w-sm flex-col gap-3 rounded-2xl bg-white p-5"
        onClick={(e) => e.stopPropagation()}
      >
        <header className="flex items-center justify-between">
          <h2 className="text-lg font-semibold">{mode === "login" ? "Masuk" : "Daftar akun"}</h2>
          <button type="button" onClick={onClose} className="rounded-full border border-slate-200 bg-white px-4 py-1.5 text-sm font-medium">
            Tutup
          </button>
        </header>

        {sentTo ? (
          <div className="flex flex-col gap-3">
            <div className="rounded-xl border border-emerald-200 bg-emerald-50 p-4 text-sm text-emerald-800">
              <p className="font-semibold">Cek email Anda</p>
              <p>
                Link verifikasi sudah dikirim ke <b>{sentTo}</b>. Buka link itu untuk mengaktifkan akun.
                Link berlaku 24 jam; periksa juga folder spam.
              </p>
            </div>
            <button type="button" onClick={() => switchMode("login")} className={LINK}>
              Kembali ke Masuk
            </button>
          </div>
        ) : (
          <>
            <form onSubmit={submit} noValidate className="flex flex-col gap-2">
              <input
                required
                name="email"
                type={mode === "register" ? "email" : "text"}
                maxLength={254}
                autoComplete={mode === "register" ? "email" : "username"}
                aria-label="Email"
                aria-invalid={!!errors.email}
                placeholder="Email"
                value={email}
                onChange={(e) => {
                  setEmail(e.target.value);
                  clear("email");
                }}
                className={`${FIELD} ${errors.email ? INVALID : ""}`}
              />
              <FieldError message={errors.email} />
              <PasswordInput
                required
                name="password"
                minLength={8}
                maxLength={72}
                autoComplete={mode === "login" ? "current-password" : "new-password"}
                aria-label="Password"
                aria-invalid={!!errors.password}
                placeholder="Password (minimal 8 karakter)"
                value={password}
                onChange={(e) => {
                  setPassword(e.target.value);
                  clear("password");
                }}
                className={`${FIELD} ${errors.password ? INVALID : ""}`}
              />
              <FieldError message={errors.password} />
              {mode === "register" && (
                <>
                  <PasswordInput
                    required
                    name="confirm"
                    maxLength={72}
                    autoComplete="new-password"
                    aria-label="Konfirmasi password"
                    aria-invalid={!!errors.confirm}
                    placeholder="Ulangi password"
                    value={confirm}
                    onChange={(e) => {
                      setConfirm(e.target.value);
                      clear("confirm");
                    }}
                    className={`${FIELD} ${errors.confirm ? INVALID : ""}`}
                  />
                  <FieldError message={errors.confirm} />
                </>
              )}
              {error && (
                <p role="alert" className="text-sm text-red-600">
                  {error}
                </p>
              )}
              {unverified && (
                <button type="button" disabled={busy} onClick={resend} className={`${LINK} self-start`}>
                  Kirim ulang email verifikasi
                </button>
              )}
              <button disabled={busy} className="rounded-xl bg-sky-700 px-4 py-2 font-semibold text-white disabled:opacity-50">
                {busy ? "Memproses…" : mode === "login" ? "Masuk" : "Daftar"}
              </button>
            </form>
            <button
              type="button"
              onClick={() => switchMode(mode === "login" ? "register" : "login")}
              className={LINK}
            >
              {mode === "login" ? "Belum punya akun? Daftar" : "Sudah punya akun? Masuk"}
            </button>
          </>
        )}
      </section>
    </div>
  );
}
