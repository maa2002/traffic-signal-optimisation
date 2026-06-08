import type { NextConfig } from "next";

// Production URLs are baked into the bundle at build time. We can't rely on
// Railway's runtime service variables for NEXT_PUBLIC_* because Nixpacks /
// Railpack don't expose them during `next build`, and .env.production is
// .gitignored so the Railway CLI tarball excludes it. Declaring them here in
// committed code is the simplest reliable path.
const PROD_API_BASE = "https://api-production-3f4c.up.railway.app";
const PROD_WS_URL = "wss://api-production-3f4c.up.railway.app/ws/sim";

const nextConfig: NextConfig = {
  env: {
    NEXT_PUBLIC_API_BASE:
      process.env.NEXT_PUBLIC_API_BASE ?? PROD_API_BASE,
    NEXT_PUBLIC_WS_URL:
      process.env.NEXT_PUBLIC_WS_URL ?? PROD_WS_URL,
  },
};

export default nextConfig;
