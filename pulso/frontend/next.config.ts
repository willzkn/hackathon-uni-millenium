import type { NextConfig } from "next";

/** API local para `npm run dev` (uvicorn). En Vercel, `/api` lo enruta vercel.json al servicio backend. */
const API_LOCAL = process.env.PULSO_API_LOCAL ?? "http://127.0.0.1:8000";

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  experimental: {
    // Recalcular la cola (política, plantilla subida) tarda ~1 min; el proxy de Next corta a los 30 s.
    proxyTimeout: 300_000,
  },
  async rewrites() {
    // Solo en desarrollo: en producción el enrutamiento de /api es de Vercel, no de Next.
    if (process.env.NODE_ENV !== "development") return [];
    return [{ source: "/api/:path*", destination: `${API_LOCAL}/api/:path*` }];
  },
};

export default nextConfig;
