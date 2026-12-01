const API_URL = process.env.API_URL ?? "http://127.0.0.1:8000";

/** @type {import('next').NextConfig} */
const nextConfig = {
  // Akar proyek frontend adalah folder ini, bukan folder induk repository.
  turbopack: { root: import.meta.dirname },
  // Browser hanya bicara ke Next.js; /api diteruskan ke FastAPI sehingga cookie tetap satu origin.
  async rewrites() {
    return [{ source: "/api/:path*", destination: `${API_URL}/api/:path*` }];
  },
};

export default nextConfig;
