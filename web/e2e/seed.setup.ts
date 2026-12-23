import { execSync } from "node:child_process";
import { test as setup } from "@playwright/test";

const SEED =
  process.env.E2E_SEED_COMMAND ??
  "docker compose -f ../compose.e2e.yaml run --rm migrate python cli.py seed";

setup("fill Fumbo with the seed world", () => {
  execSync(SEED, { stdio: "inherit" });
});
