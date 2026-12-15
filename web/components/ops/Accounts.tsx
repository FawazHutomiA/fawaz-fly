"use client";

import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { api } from "@/lib/api";
import { badge, BUTTON, CARD, DANGER, FIELD, PRIMARY, ROLE_LABEL, TABLE, TABLE_WRAP, TD, TH, type Account } from "@/lib/ops";
import { useQueryChoice, useQueryState } from "@/lib/url-state";
import { FieldError, INVALID, useFieldErrors } from "@/components/FormErrors";
import PasswordInput from "@/components/PasswordInput";
import Select from "@/components/Select";
import { Chips, EmptyState, Icon, SearchInput, TableSkeleton, useConfirm, useToast } from "@/components/ops/ui";

type List = { users: Account[]; passengers: number };
const ROLES = ["all", "admin", "staff", "passenger"] as const;
type RoleFilter = (typeof ROLES)[number];

export default function Accounts({ me }: { me: string }) {
  const [list, setList] = useState<List | null>(null);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState("staff");
  const [busy, setBusy] = useState(false);
  // Filter daftar disimpan di URL: ?q=…&role=…
  const [query, setQuery] = useQueryState("q");
  const [roleFilter, setRoleFilter] = useQueryChoice<RoleFilter>("role", ROLES, "all");
  const { errors, validate, clear } = useFieldErrors();
  const { notify } = useToast();
  const confirm = useConfirm();

  const load = useCallback(() => {
    api<List>("/api/ops/users")
      .then(setList)
      .catch((e: Error) => notify(e.message, "error"));
  }, [notify]);
  useEffect(load, [load]);

  const users = useMemo(() => list?.users ?? [], [list]);
  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    return users
      .filter((u) => roleFilter === "all" || u.role === roleFilter)
      .filter((u) => !q || u.username.includes(q));
  }, [users, query, roleFilter]);
  const count = (r: RoleFilter) => users.filter((u) => r === "all" || u.role === r).length;

  async function act(path: string, body: unknown, done: string) {
    setBusy(true);
    try {
      await api(path, "POST", body);
      notify(done);
      return true;
    } catch (e) {
      notify((e as Error).message, "error");
      return false;
    } finally {
      setBusy(false);
      load();
    }
  }

  async function toggle(u: Account) {
    if (!u.disabled) {
      const ok = await confirm({
        title: `Nonaktifkan ${u.username}?`,
        body: "Akun ini langsung keluar dari semua perangkat dan tidak bisa masuk sampai diaktifkan lagi.",
        confirm: "Nonaktifkan",
        danger: true,
      });
      if (!ok) return;
    }
    act(`/api/ops/users/${u.username}/disabled`, { disabled: !u.disabled },
      u.disabled ? `${u.username} diaktifkan.` : `${u.username} dinonaktifkan.`);
  }

  async function create(event: FormEvent) {
    event.preventDefault();
    if (!validate(event.currentTarget)) return;
    if (await act("/api/ops/users", { username, password, role }, `Akun ${username} dibuat.`)) {
      setUsername("");
      setPassword("");
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <form onSubmit={create} noValidate className={`${CARD} flex flex-col gap-3`}>
        <div>
          <h2 className="font-bold">Tambah akun petugas</h2>
          <p className="text-xs text-slate-500">Staf bisa memutuskan pembatalan dan verifikasi boarding pass. Admin juga bisa mengatur delay dan akun.</p>
        </div>
        <div className="flex flex-wrap items-start gap-2">
          <div className="flex flex-col gap-1">
            <input required name="username" minLength={3} maxLength={20} autoComplete="off" aria-label="Username"
              aria-invalid={!!errors.username} placeholder="Username" value={username}
              onChange={(e) => { setUsername(e.target.value); clear("username"); }}
              className={`${FIELD} ${errors.username ? INVALID : ""}`} />
            <FieldError message={errors.username} />
          </div>
          <div className="flex flex-col gap-1">
            <PasswordInput required name="password" minLength={8} maxLength={72} autoComplete="new-password"
              aria-label="Password" aria-invalid={!!errors.password} placeholder="Password" value={password}
              onChange={(e) => { setPassword(e.target.value); clear("password"); }}
              className={`${FIELD} ${errors.password ? INVALID : ""}`} />
            <FieldError message={errors.password} />
          </div>
          <Select label="Peran" value={role} onChange={setRole} className="w-40" options={[
            { value: "staff", label: "Staf", hint: "Pembatalan dan verifikasi" },
            { value: "admin", label: "Admin", hint: "Semua akses, termasuk akun" },
          ]} />
          <button disabled={busy} className={`${PRIMARY} py-2!`}>Buat akun</button>
        </div>
      </form>

      {!list ? <TableSkeleton rows={3} /> : (
      <>
      <div className="flex flex-wrap items-center justify-between gap-3">
        <SearchInput value={query} onChange={setQuery} placeholder="Cari username atau email…" />
        <Chips<RoleFilter>
          value={roleFilter}
          onChange={setRoleFilter}
          options={ROLES.map((r) => ({ id: r, label: r === "all" ? "Semua" : ROLE_LABEL[r], count: count(r) }))}
        />
      </div>
      {!rows.length ? (
        <EmptyState title="Tidak ada akun yang cocok" body="Ubah kata kunci atau filter peran." />
      ) : (
      <div className={TABLE_WRAP}>
        <table className={TABLE}>
          <thead>
            <tr>
              <th className={TH}>Username / email</th>
              <th className={TH}>Peran</th>
              <th className={TH}>Status</th>
              <th className={TH}>Terdaftar</th>
              <th className={TH}><span className="sr-only">Aksi</span></th>
            </tr>
          </thead>
          <tbody>
            {rows.map((u) => (
              <tr key={u.username} className="transition-colors hover:bg-indigo-50/40">
                <td className={TD}>
                  <span className="flex items-center gap-3">
                    <span className={`grid h-8 w-8 place-items-center rounded-full text-xs font-bold uppercase ${
                      u.disabled ? "bg-slate-100 text-slate-400" : "bg-gradient-to-br from-sky-600 to-navy text-white"}`}>
                      {u.username.slice(0, 2)}
                    </span>
                    <span className="font-semibold">
                      {u.username}
                      {u.username === me && <span className="ml-2 text-xs font-normal text-slate-500">(Anda)</span>}
                    </span>
                  </span>
                </td>
                <td className={TD}>
                  <span className={badge(u.role)}>{ROLE_LABEL[u.role] ?? u.role}</span>
                </td>
                <td className={`${TD} whitespace-nowrap`}>
                  {(() => {
                    const [label, text, dot] = u.disabled
                      ? ["Nonaktif", "text-slate-500", "bg-slate-300"]
                      : !u.verified
                        ? ["Belum verifikasi email", "text-amber-700", "bg-amber-400"]
                        : ["Aktif", "text-emerald-700", "bg-emerald-500"];
                    return (
                      <span className={`inline-flex items-center gap-1.5 ${text}`}>
                        <span className={`h-2 w-2 rounded-full ${dot}`} />
                        {label}
                      </span>
                    );
                  })()}
                </td>
                <td className={`${TD} whitespace-nowrap text-slate-500`}>
                  {new Date(u.created).toLocaleDateString("id-ID", { dateStyle: "medium" })}
                </td>
                <td className={`${TD} text-right`}>
                  {u.username !== me && (
                    <button type="button" disabled={busy} className={u.disabled ? BUTTON : DANGER} onClick={() => toggle(u)}>
                      {u.disabled ? "Aktifkan" : "Nonaktifkan"}
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
        <p className="flex items-center gap-2 border-t border-slate-100 px-4 py-2.5 text-xs text-slate-500">
          <Icon name="accounts" className="h-4 w-4" />
          Menampilkan {rows.length} dari {users.length} akun · {list.passengers} penumpang mendaftar sendiri dengan email
        </p>
      </div>
      )}
      </>
      )}
    </div>
  );
}
