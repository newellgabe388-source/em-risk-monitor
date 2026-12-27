import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig } from "@playwright/test";

const python = process.platform === "win32" ? "..\\.venv\\Scripts\\python" : "../.venv/bin/python";
const PORT = "8123";
// Synthetic data in a scratch folder. Playwright reads this file more than once, so the folder is passed on.
process.env.BROWSER_TEST_DATA ??= mkdtempSync(join(tmpdir(), "em-risk-"));

export default defineConfig({
  testDir: "browser-tests",
  fullyParallel: true,
  use: { baseURL: `http://127.0.0.1:${PORT}` },
  projects: [
    { name: "desktop", use: { viewport: { width: 1360, height: 900 } } },
    { name: "phone", use: { viewport: { width: 390, height: 844 } } },
  ],
  webServer: {
    command: `${python} -m tests.synthetic && ${python} -m app.main`,
    cwd: "../backend",
    url: `http://127.0.0.1:${PORT}/api/overview`,
    // Blank values win over .env, so a test can never download, use a key or cost money.
    env: { DATA_DIR: process.env.BROWSER_TEST_DATA, PORT, PUBLIC_HOST: "", REFRESH_INTERVAL_HOURS: "", FRED_API_KEY: "", ANTHROPIC_API_KEY: "" },
  },
});
