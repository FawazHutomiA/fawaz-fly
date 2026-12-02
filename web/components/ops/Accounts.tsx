"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api";
import { BUTTON, CARD, FIELD, type Account } from "@/lib/ops";

type List = { users: Account[]; demo_accounts: number };

export default function Accounts({ me }: { me: string }) {
  const [list, setList] = useState<List | null>(null);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState("staff");
  const [message, setMessage] = useState("");

  const load = useCallback(() => {
    api<List>("/api/ops/users")
      .then(setList)
      .catch((e: Error) => setMessage(e.message));
  }, []);
  useEffect(load, [load]);

  async function act(path: string, body: unknown, done: string) {
    setMessage("");
    try {
      await api(path, "POST", body);
      setMessage(done);
      return true;
    } catch (e) {
      setMessage((e as Error).message);
      return false;
    } finally {
      load();
    }
  }

  async function create(event: FormEvent) {
    event.preventDefault();
    if (await act("/api/ops/users", { username, password, role }, "Akun dibuat.")) {
      setUsername("");
      setPassword("");
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <form onSubmit={create} className={`${CARD} flex flex-wrap items-center gap-2`}>
        <input required minLength={3} maxLength={20} autoComplete="off" aria-label="Username baru"
          placeholder="Username" value={username} onChange={(e) => setUsername(e.target.value)} className={FIELD} />
        <input required type="password" minLength={8} maxLength={72} autoComplete="new-password"
          aria-label="Password baru" placeholder="Password" value={password}
          onChange={(e) => setPassword(e.target.value)} className={FIELD} />
        <select aria-label="Peran" value={role} onChange={(e) => setRole(e.target.value)} className={FIELD}>
          <option value="staff">Staf</option>
          <option value="admin">Admin</option>
        </select>
        <button className={BUTTON}>Buat akun petugas</button>
      </form>
      <p role="status" className="text-sm">{message}</p>
      <ul className="flex flex-col gap-2">
        {list?.users.map((u) => (
          <li key={u.username} className={`${CARD} flex items-center justify-between gap-2`}>
            <span className="text-sm">
              <b>{u.username}</b> · {u.role}
              {u.disabled ? " · nonaktif" : ""}
            </span>
            {u.username !== me && (
              <button
                type="button"
                className={BUTTON}
                onClick={() =>
                  act(`/api/ops/users/${u.username}/disabled`, { disabled: !u.disabled }, "Disimpan.")
                }
              >
                {u.disabled ? "Aktifkan" : "Nonaktifkan"}
              </button>
            )}
          </li>
        ))}
      </ul>
      {list && <p className="text-sm text-slate-500">Akun demo: {list.demo_accounts}</p>}
    </div>
  );
}
