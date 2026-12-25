import { type ChildProcess, execFileSync, spawn } from "node:child_process";
import { once } from "node:events";
import path from "node:path";
import { chromium, expect, type Page, test } from "@playwright/test";

// Uses its own database and ports and a stand-in model, so it costs nothing and
// cannot touch real universes. It does restart the shared Postgres container.
const ROOT = path.resolve(__dirname, "../../..");
const NEXUS = path.join(ROOT, "apps/nexus");
const PYTHON = path.join(
  NEXUS,
  process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python",
);
const APP = "http://localhost:3100";
const API = "http://localhost:8100";

const compose = (...args: string[]) =>
  execFileSync("docker", ["compose", ...args], { cwd: ROOT, stdio: "pipe" });
const sql = (statement: string) =>
  compose("exec", "-T", "archive", "psql", "-U", "elsewhere", "-c", statement);

let nexus: ChildProcess | undefined;

async function startNexus() {
  nexus = spawn(PYTHON, ["-m", "uvicorn", "api.main:app", "--port", "8100"], {
    cwd: NEXUS,
    stdio: "ignore",
    env: {
      ...process.env,
      NEXUS_FAKE_MODEL: "1",
      BROWSER_ORIGIN: APP,
      DATABASE_URL: "postgresql://elsewhere:elsewhere@127.0.0.1:5432/elsewhere_e2e",
    },
  });
  await expect
    .poll(() => fetch(`${API}/health`).then((r) => r.ok, () => false), { timeout: 30_000 })
    .toBe(true);
}

async function stopNexus() {
  if (!nexus || nexus.exitCode !== null) return;
  const gone = once(nexus, "exit");
  nexus.kill();
  await gone;
}

test.beforeAll(async () => {
  sql("DROP DATABASE IF EXISTS elsewhere_e2e WITH (FORCE)");
  sql("CREATE DATABASE elsewhere_e2e");
  await startNexus();
});
test.afterAll(stopNexus);

const inside = (page: Page) => page.frameLocator("iframe");
const addressBar = (page: Page) => page.getByRole("combobox", { name: "Address" });

async function markOf(page: Page, address: string) {
  await expect(addressBar(page)).toHaveValue(address);
  await expect(inside(page).locator("h1")).toHaveText(address);
  return inside(page).locator("#mark").innerText();
}

test("three linked sites survive closing everything", async ({}, info) => {
  const profile = info.outputPath("profile");
  let browser = await chromium.launchPersistentContext(profile);
  let page = browser.pages()[0];
  await page.goto(APP);

  await page.getByLabel("Reality ID or name").fill("dreams, but wetter");
  await page.getByRole("button", { name: "Open portal" }).click();
  await expect(page.getByText("still sealed. For now")).toBeVisible();

  await page.getByLabel("Reality ID or name").fill("u-00001");
  await page.getByRole("button", { name: "Open portal" }).click();

  const marks: Record<string, string> = {};
  marks["dreambank.uni"] = await markOf(page, "dreambank.uni");
  for (const next of ["sleepedia.uni", "nightmarket.uni"]) {
    await inside(page).getByRole("link", { name: next }).click();
    marks[next] = await markOf(page, next);
  }
  await page.getByRole("button", { name: "Back" }).click();
  expect(await markOf(page, "sleepedia.uni")).toBe(marks["sleepedia.uni"]);

  // A second tab, opened the way people open them.
  await inside(page).getByRole("link", { name: "dreamwatch.uni" }).click({ button: "middle" });
  await page.getByRole("button", { name: "dreamwatch.uni", exact: true }).click();
  marks["dreamwatch.uni"] = await markOf(page, "dreamwatch.uni");

  await browser.close();
  await stopNexus();
  compose("restart", "archive");
  compose("up", "-d", "--wait");
  await startNexus();

  browser = await chromium.launchPersistentContext(profile);
  page = browser.pages()[0];
  await page.goto(APP);

  expect(await markOf(page, "dreamwatch.uni")).toBe(marks["dreamwatch.uni"]);
  await page.getByRole("button", { name: "Placeholder for sleepedia.uni", exact: true }).click();
  expect(await markOf(page, "sleepedia.uni")).toBe(marks["sleepedia.uni"]);
  await page.getByRole("button", { name: "Forward" }).click();
  expect(await markOf(page, "nightmarket.uni")).toBe(marks["nightmarket.uni"]);
  await addressBar(page).fill("Dreambank.uni/");
  await addressBar(page).press("Enter");
  expect(await markOf(page, "dreambank.uni")).toBe(marks["dreambank.uni"]);

  // A new edition reads differently, and the old one is still there.
  await page.getByRole("button", { name: "Editions" }).click();
  await page.getByRole("button", { name: "Listen for a new edition" }).click();
  await expect(inside(page).locator("#mark")).not.toHaveText(marks["dreambank.uni"]);
  await page.getByRole("button", { name: "Editions" }).click();
  await expect(page.getByText("Edition 2, showing now")).toBeVisible();
  await page.getByRole("button", { name: /Edition 1/ }).click();
  await expect(inside(page).locator("#mark")).toHaveText(marks["dreambank.uni"]);

  await page.getByRole("button", { name: "History" }).click();
  await expect(page.getByRole("complementary").getByRole("listitem").first()).toContainText("dreambank.uni");
  await browser.close();
});
