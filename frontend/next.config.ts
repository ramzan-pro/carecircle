import type { NextConfig } from "next";

// The browser (laptop or phone) talks only to this Next.js app. Calls to /api/* are forwarded to the
// FastAPI backend, which therefore only needs to listen on this computer (127.0.0.1).
const BACKEND = process.env.BACKEND_INTERNAL_URL || "http://127.0.0.1:8001";

const nextConfig: NextConfig = {
  async rewrites() {
    // On Vercel the browser calls the backend directly (NEXT_PUBLIC_API_URL); only forward when a backend
    // address is configured, never to this machine's 127.0.0.1.
    if (process.env.VERCEL && !process.env.BACKEND_INTERNAL_URL) return [];
    return [{ source: "/api/:path*", destination: `${BACKEND}/api/:path*` }];
  },
  // Let phones/tablets on the home network load the dev server (comma-separated hosts/IPs).
  allowedDevOrigins: (process.env.ALLOWED_DEV_ORIGINS || "192.168.1.3").split(",").map((s) => s.trim()).filter(Boolean),
  experimental: {
    // document uploads are up to 15 MB
    proxyClientMaxBodySize: "16mb",
    // agent workflows with real Claude (weekly menu, document reading) can take 30–90 s
    proxyTimeout: 180_000,
  },
};

export default nextConfig;
