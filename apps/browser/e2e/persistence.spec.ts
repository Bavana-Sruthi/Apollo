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
const APP = "http://localhost:8100"; // NEXUS serves the interface itself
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
      BACKUPS: path.join(ROOT, ".run", "test-shelf"),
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
const sheetsOf = (page: Page) => page.getByRole("list", { name: "Correspondence" }).getByRole("listitem");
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

  // Imagine a world, watch it come through, step in, and come back out.
  await page.getByLabel("Reality ID or name").fill("dreams, but wetter");
  await page.getByRole("button", { name: "Open portal" }).click();
  await expect(page.getByRole("heading", { name: "Placeholder Reach" })).toBeVisible();
  await expect(page.getByText("They pay in wicks.")).toBeVisible();
  await page.getByRole("button", { name: "Step through" }).click();
  await expect(addressBar(page)).toHaveValue(/^dimming\.[a-z]{3,5}$/);
  const elsewhere = await addressBar(page).inputValue();
  const elsewhereMark = await markOf(page, elsewhere);
  await page.getByRole("button", { name: "Leave" }).click();

  // Nothing is at U-00000. But somewhere always is.
  await page.getByLabel("Reality ID or name").fill("u-0");
  await page.getByRole("button", { name: "Open portal" }).click();
  await expect(page.getByText("Nothing answers at U-00000.")).toBeVisible();
  await page.getByRole("button", { name: "Surprise me" }).click();
  await expect(page.getByRole("button", { name: "Step through" })).toBeVisible();
  await page.getByRole("button", { name: "Back to the chart" }).click();
  await expect(page.getByText("Charted: 3.")).toBeVisible();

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

  // Words in the address bar are a search. What it finds can be opened, and stays found.
  const results = page.getByRole("list", { name: "Results" }).getByRole("link");
  await addressBar(page).fill("Moon ferries");
  await addressBar(page).press("Enter");
  // With little free memory, ORACLE only looks further if it is asked to.
  const further = page.getByRole("button", { name: "Look further out" });
  await expect(further.or(results.first())).toBeVisible();
  if (await further.isVisible()) await further.click();
  await expect(results).toHaveCount(4);
  await results.filter({ hasText: "Museum notes on Moon ferries" }).click();
  marks["ferry"] = await markOf(page, "moon-ferries-museum.uni/notes");
  await page.getByRole("button", { name: "Back" }).click();
  await expect(results).toHaveCount(4);
  await addressBar(page).fill("dreamwatch.uni");
  await addressBar(page).press("Enter");
  await markOf(page, "dreamwatch.uni");

  // Somebody answers for the site. Writing to them is private, and an answer comes back.
  await page.getByRole("region", { name: "People here" }).getByRole("button").first().click();
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(/^Placeholder /);
  const person = await page.getByRole("heading", { level: 1 }).innerText();
  const sheets = sheetsOf(page);
  await page.locator("textarea").fill("Is anybody awake?");
  await page.locator("textarea").press("Control+Enter");
  await expect(sheets).toHaveCount(2);
  await expect(sheets.last()).toContainText("You wrote: Is anybody awake?");
  await expect(sheets.last()).toContainText(/[0-9a-f]{8}\./);
  const answered = await sheets.last().innerText();
  await page.getByRole("button", { name: "Back" }).click();
  await markOf(page, "dreamwatch.uni");

  // Time stands still here until it is told not to. Then things happen, and pages fall behind.
  await page.getByRole("button", { name: "Chronicle" }).click();
  await expect(page.getByText("Time stands still here.")).toBeVisible();
  await page.getByRole("button", { name: "Let a year pass" }).click();
  await expect(page.getByText(/^Day 1 of 2187\./)).toBeVisible();
  const events = page.getByRole("list", { name: "Events" }).getByRole("listitem");
  await expect.poll(() => events.count()).toBeGreaterThan(10);
  const past = await events.last().innerText();
  await page.getByRole("button", { name: "Back" }).click();
  expect(await markOf(page, "dreamwatch.uni")).toBe(marks["dreamwatch.uni"]); // a page stays as it was found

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

  // Searches are remembered, and find what they found.
  await page.getByRole("button", { name: "Search", exact: true }).click();
  await page.getByRole("button", { name: "Moon ferries", exact: true }).click();
  await expect(page.getByRole("list", { name: "Results" }).getByRole("link")).toHaveCount(4);
  await page.getByRole("link", { name: "Placeholder for moon-ferries-museum.uni/notes" }).click();
  expect(await markOf(page, "moon-ferries-museum.uni/notes")).toBe(marks["ferry"]);
  await addressBar(page).fill("dreambank.uni");
  await addressBar(page).press("Enter");
  await markOf(page, "dreambank.uni");

  // The year that passed is still there, as it was.
  await page.getByRole("button", { name: "Chronicle" }).click();
  await expect(page.getByText(/^Day 1 of 2187\./)).toBeVisible();
  await expect.poll(() => page.getByRole("list", { name: "Events" }).getByRole("listitem").allInnerTexts()).toContain(past);
  await page.getByRole("button", { name: "Back" }).click();
  await markOf(page, "dreambank.uni");

  // So are letters.
  await page.getByRole("button", { name: "Letters" }).click();
  await page.getByRole("complementary", { name: "Letters" }).getByRole("button", { name: person }).click();
  await expect(sheetsOf(page)).toHaveCount(2);
  expect(await sheetsOf(page).last().innerText()).toBe(answered);
  await page.getByRole("button", { name: "Back" }).click();
  await markOf(page, "dreambank.uni");

  // A new edition reads differently, and the old one is still there.
  await page.getByRole("button", { name: "Editions" }).click();
  await page.getByRole("button", { name: "Listen for a new edition" }).click();
  await expect(inside(page).locator("#mark")).not.toHaveText(marks["dreambank.uni"]);
  await page.getByRole("button", { name: "Editions" }).click();
  await expect(page.getByText("Edition 2, showing now")).toBeVisible();
  await page.getByRole("button", { name: /Edition 1/ }).click();
  await expect(inside(page).locator("#mark")).toHaveText(marks["dreambank.uni"]);

  // The other reality is still there too, with its own tabs and history.
  await page.getByRole("button", { name: /Go to another reality/ }).click();
  await page.getByRole("complementary", { name: "Realities" }).getByRole("button").nth(1).click();
  if ((await addressBar(page).inputValue()) !== elsewhere) {
    await page.getByRole("button", { name: /Go to another reality/ }).click();
    await page.getByRole("complementary", { name: "Realities" }).getByRole("button").nth(2).click();
  }
  expect(await markOf(page, elsewhere)).toBe(elsewhereMark);
  await page.getByRole("button", { name: /Go to another reality/ }).click();
  await page.getByRole("button", { name: /The Dream Economy/ }).click();
  await expect(addressBar(page)).toHaveValue("dreambank.uni");

  await page.getByRole("button", { name: "History" }).click();
  await expect(page.getByRole("complementary").getByRole("listitem").first()).toContainText("dreambank.uni");
  await browser.close();
});
