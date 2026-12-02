import nextEnv from "@next/env";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const { loadEnvConfig } = nextEnv;
const here = dirname(fileURLToPath(import.meta.url));
loadEnvConfig(join(here, ".."));

const publishableKey =
  process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY ||
  process.env.CLERK_PUBLISHABLE_KEY ||
  "";
const apiOrigin = process.env.EXAM_API_ORIGIN || "http://127.0.0.1:8000";

/** @type {import('next').NextConfig} */
const nextConfig = {
  allowedDevOrigins: ["127.0.0.1"],
  agentRules: false,
  turbopack: {
    root: here,
  },
  ...(publishableKey
    ? { env: { NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY: publishableKey } }
    : {}),
  async rewrites() {
    if (process.env.VERCEL) {
      return [];
    }
    return [
      { source: "/exam/:path*", destination: `${apiOrigin}/exam/:path*` },
      { source: "/health", destination: `${apiOrigin}/health` },
    ];
  },
};

export default nextConfig;
