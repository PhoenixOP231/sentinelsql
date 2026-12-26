import { defineConfig, devices } from "@playwright/test";
import fs from "node:fs";
import path from "node:path";

const cachedChromium = process.env.LOCALAPPDATA
  ? path.join(
      process.env.LOCALAPPDATA,
      "ms-playwright",
      "chromium-1260",
      "chrome-win64",
      "chrome.exe"
    )
  : "";

const useCached = cachedChromium && fs.existsSync(cachedChromium);

export default defineConfig({
  testDir: "./e2e",
  timeout: 45_000,
  expect: {
    timeout: 10_000,
  },
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: process.env.E2E_BASE_URL || "http://127.0.0.1:3000",
    trace: "retain-on-failure",
    viewport: { width: 1440, height: 900 },
    launchOptions: useCached ? { executablePath: cachedChromium } : undefined,
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } },
    },
  ],
});
