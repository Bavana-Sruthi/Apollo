import { defineConfig } from "@playwright/test";

const env = {
  NEXT_DIST_DIR: ".next-e2e",
  NEXT_PUBLIC_NEXUS_URL: "http://localhost:8100",
};

export default defineConfig({
  testDir: "e2e",
  timeout: 120_000,
  workers: 1,
  webServer: {
    command: "npx next build && npx next start -p 3100",
    url: "http://localhost:3100",
    env,
    timeout: 240_000,
  },
});
