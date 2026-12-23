import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react()],
  resolve: { tsconfigPaths: true },
  test: {
    environment: "jsdom",
    include: ["__tests__/**/*.test.{ts,tsx}"],
    setupFiles: ["./vitest.setup.ts"],
    // `server.ts` runs only while Next.js builds a page, so Playwright tests it.
    coverage: { include: ["lib/**"], exclude: ["lib/api/server.ts"], thresholds: { lines: 85 } },
  },
});
