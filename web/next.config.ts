import type { NextConfig } from "next";

// The first look at a table waits up to 45 s for Fumbo's layout, and nothing is sent meanwhile.
const SERVICE_TIMEOUT_MS = 90_000;

const service = process.env.SERVICE_URL;

const nextConfig: NextConfig = {
  output: "standalone",
  poweredByHeader: false,
  agentRules: false, // the instructions for agents are in the AGENTS.md at the root
  experimental: { proxyTimeout: SERVICE_TIMEOUT_MS },
  // The gateway does this in production (architecture §9.4).
  rewrites: async () =>
    service ? [{ source: "/api/:path*", destination: `${service}/api/:path*` }] : [],
  headers: async () => [
    {
      source: "/:path*",
      headers: [
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "Referrer-Policy", value: "same-origin" },
      ],
    },
  ],
};

export default nextConfig;
