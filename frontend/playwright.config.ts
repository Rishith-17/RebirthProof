import { defineConfig } from "@playwright/test";
import fs from "node:fs";
import os from "node:os";
import path from "node:path";

// One isolated data directory per test session. The main process wipes it once; workers inherit the env var.
if (!process.env.RP_E2E_DATA_DIR) {
  process.env.RP_E2E_DATA_DIR = path.join(os.tmpdir(), "rebirthproof-e2e");
  fs.rmSync(process.env.RP_E2E_DATA_DIR, { recursive: true, force: true });
  fs.mkdirSync(process.env.RP_E2E_DATA_DIR, { recursive: true });
}
const PORT = Number(process.env.RP_E2E_PORT ?? 8017);
const root = path.resolve(process.cwd(), ".."); // run from frontend/: `npm run test:e2e`

export default defineConfig({
  testDir: "e2e",
  workers: 1, // one backend, one Docker host: real isolated executions are serialised
  fullyParallel: false,
  timeout: 6 * 60_000,
  expect: { timeout: 120_000 },
  reporter: [["list"]],
  use: { baseURL: `http://127.0.0.1:${PORT}`, viewport: { width: 1440, height: 900 }, actionTimeout: 30_000, trace: "retain-on-failure" },
  webServer: {
    command: `python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port ${PORT}`,
    cwd: root,
    url: `http://127.0.0.1:${PORT}/api/health`,
    reuseExistingServer: false,
    timeout: 60_000,
    env: { RP_DATA_DIR: process.env.RP_E2E_DATA_DIR!, RP_LAZARUS_MODEL_ID: "", RP_PUBLIC_DEMO: "" }, // never a live model in e2e
  },
});
