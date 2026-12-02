/** Panggil API; melempar Error dengan pesan dari server jika gagal. */
export async function api<T>(path: string, method = "GET", body?: unknown): Promise<T> {
  const response = await fetch(path, {
    method,
    // x-fawazfly: server menolak permintaan perubahan tanpa header ini (perlindungan CSRF).
    headers: { "x-fawazfly": "1", ...(body ? { "Content-Type": "application/json" } : {}) },
    body: body ? JSON.stringify(body) : undefined,
  });
  const data = await response.json().catch(() => null);
  if (!response.ok || !data) {
    throw new Error(typeof data?.detail === "string" ? data.detail : "Server tidak bisa dihubungi.");
  }
  return data as T;
}
