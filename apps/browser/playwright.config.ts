import { defineConfig } from "@playwright/test";

/** Builds the interface as it is released. Each test starts a NEXUS of its own, which serves it. */
export default defineConfig({
  testDir: "e2e",
  timeout: 120_000,
  workers: 1,
  globalSetup: "./e2e/build.ts",
});
