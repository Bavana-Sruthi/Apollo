import { type ChildProcess, execFileSync, spawn } from "node:child_process";
import { once } from "node:events";
import { mkdtempSync, readFileSync } from "node:fs";
import { createServer } from "node:http";
import { tmpdir } from "node:os";
import path from "node:path";
import { expect, type Page, test } from "@playwright/test";

// The instrument itself: finding one's way, settings, backups, keys, and what happens when something fails.
// Own database, own folder for backups, stand-in model.
const ROOT = path.resolve(__dirname, "../../..");
const NEXUS = path.join(ROOT, "apps/nexus");
const PYTHON = path.join(NEXUS, process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python");
const APP = "http://localhost:8100";
const DATABASE = "elsewhere_e2e_instrument";
const SHELF = mkdtempSync(path.join(tmpdir(), "elsewhere-shelf-"));
let nexus: ChildProcess | undefined;

const sql = (statement: string, database = "elsewhere") =>
  execFileSync("docker", ["compose", "exec", "-T", "archive", "psql", "-U", "elsewhere", "-d", database, "-tAc", statement], { cwd: ROOT, stdio: "pipe" }).toString().trim();

async function startNexus() {
  nexus = spawn(PYTHON, ["-m", "uvicorn", "api.main:app", "--port", "8100"], {
    cwd: NEXUS,
    stdio: "ignore",
    env: { ...process.env, NEXUS_FAKE_MODEL: "1", BROWSER_ORIGIN: APP, VISIT_WAIT_SECONDS: "0.5", PREFETCH_PAGES: "0", BACKUPS: SHELF, DATABASE_URL: `postgresql://elsewhere:elsewhere@127.0.0.1:5432/${DATABASE}` },
  });
  await expect.poll(() => fetch(`${APP}/health`).then((r) => r.ok, () => false), { timeout: 30_000 }).toBe(true);
}
async function stopNexus() {
  if (!nexus || nexus.exitCode !== null) return;
  const gone = once(nexus, "exit");
  nexus.kill();
  await gone;
}

test.beforeAll(async () => {
  sql(`DROP DATABASE IF EXISTS ${DATABASE} WITH (FORCE)`);
  sql(`CREATE DATABASE ${DATABASE}`);
  await startNexus();
});
test.afterAll(async () => {
  await stopNexus();
  for (const name of sql(`SELECT datname FROM pg_database WHERE datname LIKE '${DATABASE}%'`).split("\n").filter(Boolean)) sql(`DROP DATABASE ${name.trim()} WITH (FORCE)`);
});

const bar = (page: Page) => page.getByRole("combobox", { name: "Address" });
const inside = (page: Page) => page.frameLocator("iframe");
async function enterDreams(page: Page) {
  await page.goto(APP);
  await page.getByLabel("Reality ID or name").fill("u-00001");
  await page.getByRole("button", { name: "Open portal" }).click();
  await expect(inside(page).locator("h1")).toHaveText("dreambank.uni");
}
const goTo = async (page: Page, address: string) => {
  await bar(page).fill(address);
  await bar(page).press("Enter");
};

test("a first visitor is shown round, or not", async ({ page }) => {
  await page.goto(APP);
  await expect(page.getByText("Nothing in them is real.")).toBeVisible();
  await page.getByRole("button", { name: "Let the instrument show you round" }).click();
  const guide = page.getByRole("dialog");
  await expect(guide).toContainText("invented by a language model on this computer");
  await guide.getByRole("button", { name: "Go on" }).click();
  await expect(guide).toContainText("PostgreSQL");
  await expect(guide).toContainText("Memory");
  await guide.getByRole("button", { name: "Go on" }).click();
  await expect(guide).toContainText("You can pull the plug");
  await guide.getByRole("button", { name: "Go on" }).click();
  await guide.getByLabel("What kind of place").fill("a country of umbrellas");
  await guide.getByRole("button", { name: "Find it" }).click();
  await expect(page.getByRole("button", { name: "Step through" })).toBeVisible();
  await page.reload();
  await expect(page.getByText("Charted: 2.")).toBeVisible();
  await expect(page.getByText("First time here?")).toHaveCount(0); // it is asked once
});

test("bookmarks, suggestions and keys", async ({ page }) => {
  await enterDreams(page);
  await page.getByRole("button", { name: "Mark this page" }).click();
  await expect(page.getByRole("button", { name: "Forget this page" })).toBeVisible();
  await goTo(page, "sleepedia.uni");
  await expect(inside(page).locator("h1")).toHaveText("sleepedia.uni");
  await expect(page.getByRole("button", { name: "Mark this page" })).toBeVisible();

  // The keys work in the instrument and inside a page alike.
  await inside(page).locator("h1").click();
  await page.keyboard.press("Alt+ArrowLeft");
  await expect(bar(page)).toHaveValue("dreambank.uni");
  await inside(page).locator("h1").click();
  await page.keyboard.press("Control+l");
  await expect(bar(page)).toBeFocused();

  // What was marked comes first, and can be chosen without a mouse.
  await page.keyboard.type("dream");
  const list = page.getByRole("listbox", { name: "Suggestions" });
  await expect(list.getByRole("option").first()).toContainText("dreambank.uni");
  await expect(list.getByRole("option").filter({ hasText: "dreamwatch.uni" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(list).toBeHidden();
  await bar(page).fill("sleep");
  await expect(list.getByRole("option").first()).toContainText("sleepedia.uni");
  await page.keyboard.press("ArrowDown");
  await expect(list.getByRole("option").first()).toHaveAttribute("aria-selected", "true");
  await page.keyboard.press("Enter");
  await expect(inside(page).locator("h1")).toHaveText("sleepedia.uni");

  await page.keyboard.press("Alt+b");
  const marks = page.getByRole("complementary", { name: "Bookmarks" });
  await marks.getByRole("button", { name: /Placeholder for dreambank.uni/ }).first().click();
  await expect(bar(page)).toHaveValue("dreambank.uni");
  await page.keyboard.press("Alt+t");
  await expect(page.getByRole("button", { name: /^Close / })).toHaveCount(2);
  await page.keyboard.press("Alt+w");
  await expect(page.getByRole("button", { name: /^Close / })).toHaveCount(0);
  await page.getByRole("button", { name: "Leave", exact: true }).focus();
  await page.keyboard.press("?");
  await expect(page.getByRole("dialog", { name: "Keys and hints" })).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(page.getByRole("dialog")).toHaveCount(0);

  // Only the page, and back.
  await page.getByRole("button", { name: "Only the page" }).click();
  await expect(bar(page)).toHaveCount(0);
  await page.getByRole("button", { name: "Bring the instrument back" }).click();
  await expect(bar(page)).toBeVisible();
  await page.reload();
  await expect(bar(page)).toHaveValue("dreambank.uni");
  await page.getByRole("button", { name: "Bookmarks" }).click();
  await expect(marks).toContainText("dreambank.uni");
});

test("a page can be let go, and one that failed can be tried again", async ({ page }) => {
  await enterDreams(page);
  await goTo(page, "slow.uni");
  await expect(page.getByRole("heading", { name: "Tuning in slow.uni" })).toBeVisible();
  await expect(page.getByRole("list", { name: "How far along it is" })).toBeVisible();
  await page.getByRole("button", { name: "Let it go" }).click();
  await expect(page.getByRole("heading", { name: "slow.uni was let go" })).toBeVisible();
  await goTo(page, "broken.uni");
  await expect(page.getByRole("heading", { name: "broken.uni did not come through" })).toBeVisible();
  await expect(page.getByText("This computer ran out of memory.")).toBeVisible();
  await page.getByRole("button", { name: "Look at the settings" }).click();
  await expect(page.getByRole("dialog", { name: "The back of the instrument" })).toBeVisible();
  await page.keyboard.press("Escape");
  await page.getByRole("button", { name: "Try again" }).click();
  await expect(inside(page).locator("h1")).toHaveText("broken.uni");
});

test("when the line dies, it says so, and everything goes on afterwards", async ({ page }) => {
  await enterDreams(page);
  await stopNexus();
  await goTo(page, "nightmarket.uni");
  await expect(page.getByText("The line is dead. Listening for it.")).toBeVisible();
  await startNexus();
  await expect(page.getByText("The line is dead.")).toHaveCount(0, { timeout: 15_000 });
  await expect(inside(page).locator("h1")).toHaveText("nightmarket.uni"); // nobody had to press anything
});

test("settings, a backup, and putting it back", async ({ page }) => {
  await enterDreams(page);
  await page.getByRole("button", { name: "Settings" }).click();
  const back = page.getByRole("dialog", { name: "The back of the instrument" });
  await back.getByRole("radio", { name: "Processor" }).check({ force: true });
  await expect.poll(() => fetch(`${APP}/system`).then((r) => r.json()).then((s) => s.settings.inference)).toBe("cpu");
  await back.getByRole("button", { name: "Back to how it came" }).click();
  await expect.poll(() => fetch(`${APP}/system`).then((r) => r.json()).then((s) => s.settings.inference)).toBe("auto");

  await back.getByRole("button", { name: "Look and sound" }).click();
  await back.getByRole("radio", { name: "None" }).check({ force: true });
  await expect(page.locator("html[data-still]")).toHaveCount(1);
  await back.getByRole("switch", { name: "Small sounds" }).click();
  await expect(back.getByRole("switch", { name: "Small sounds" })).toHaveAttribute("aria-checked", "true");

  await back.getByRole("button", { name: "Condition" }).click();
  await expect(back).toContainText("NEXUS");
  await back.getByRole("button", { name: "Show the log" }).click();
  await expect(back.getByLabel("The last lines of the log")).toBeVisible();

  await back.getByRole("button", { name: "Archive" }).click();
  await back.getByRole("button", { name: "Make a backup" }).click();
  await expect(back.getByText(/^Backed up and read back/)).toBeVisible();
  await back.getByRole("button", { name: "Check it" }).first().click();
  await expect(back.getByText(/^It is whole/)).toBeVisible();
  const packed = page.waitForEvent("download");
  await back.getByRole("link", { name: "Pack it" }).last().click();
  const parcel = await (await packed).path();
  await page.keyboard.press("Escape");

  // Something happens that the backup does not have.
  await goTo(page, "insomnia.club");
  await expect(inside(page).locator("h1")).toHaveText("insomnia.club");
  const pages = () => Number(sql("SELECT count(*) FROM pages", DATABASE));
  const before = pages();
  await page.getByRole("button", { name: "Settings" }).click();
  await back.getByRole("button", { name: "Archive" }).click();
  await back.getByRole("button", { name: "Put it back" }).first().click();
  await expect(back.getByRole("alertdialog")).toContainText("set aside, not deleted");
  await back.getByRole("button", { name: "Leave it" }).click();
  expect(pages()).toBe(before);
  await back.getByRole("button", { name: "Put it back" }).first().click();
  await back.getByRole("button", { name: "Put this back" }).click();
  await expect(back.getByText(/^The archive is as it was/)).toBeVisible({ timeout: 20_000 });
  expect(pages()).toBe(before - 1);
  await expect(back.getByRole("region", { name: "Set aside" })).toBeVisible();

  // A world that is here already does not come in twice, and nonsense not at all.
  const field = back.getByLabel("A world somebody packed");
  await field.setInputFiles({ name: "x.elsewhere", mimeType: "application/octet-stream", buffer: readFileSync(parcel) });
  await expect(back.getByRole("alert")).toContainText("here already");
  await field.setInputFiles({ name: "x.elsewhere", mimeType: "application/octet-stream", buffer: Buffer.from("nonsense") });
  await expect(back.getByRole("alert")).toContainText("not a file ELSEWHERE made");
});

test("a page cannot do anything but be read", async ({ page }) => {
  // Another server, which has to stay without a visitor. The browser also reports what it has blocked, so that cannot be counted.
  const strangers: string[] = [];
  const evil = createServer((request, answer) => {
    strangers.push(request.url!);
    answer.end();
  }).listen(8199, "127.0.0.1");
  await fetch("http://127.0.0.1:8199/hello");
  expect(strangers.splice(0)).toEqual(["/hello"]);
  await enterDreams(page);
  await goTo(page, "sleepedia.uni");
  await expect(inside(page).locator("h1")).toHaveText("sleepedia.uni");
  // As if all of the washing had failed and this had been in the archive.
  sql(`UPDATE pages SET html = '<h1>sleepedia.uni</h1><script>parent.owned = 1</script><img src=x onerror="parent.owned = 1"><img src="http://127.0.0.1:8199/x.png"><a id="out" href="http://127.0.0.1:8199/" target="_top">out</a><form action="http://127.0.0.1:8199"><button id="send">send</button></form><meta http-equiv="refresh" content="0;url=http://127.0.0.1:8199/">', css = 'body{background:url(http://127.0.0.1:8199/y.png)}@import "http://127.0.0.1:8199/z.css";' WHERE address = 'sleepedia.uni'`, DATABASE);
  await page.reload();
  await expect(inside(page).locator("#out")).toBeVisible();
  await inside(page).locator("#send").click();
  await inside(page).locator("#out").click();
  await page.waitForTimeout(700);
  expect(await page.evaluate(() => (window as unknown as { owned?: number }).owned)).toBeUndefined();
  expect(page.url()).toBe(`${APP}/`);
  expect(strangers).toEqual([]);
  await expect(bar(page)).toHaveValue("sleepedia.uni");
  evil.close();
});

test("it can be used at any width, and without a mouse", async ({ page }) => {
  await page.setViewportSize({ width: 380, height: 740 });
  await enterDreams(page);
  for (const name of ["Search", "Journal", "Settings", "Leave"]) await expect(page.getByRole("button", { name, exact: true })).toBeInViewport();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(380);
  await page.getByRole("button", { name: "Leave", exact: true }).click();
  await page.setViewportSize({ width: 1280, height: 850 });
  await page.getByRole("button", { name: /^Open The Dream Economy/ }).focus();
  await page.keyboard.press("Enter");
  await expect(inside(page).locator("h1")).toHaveText("dreambank.uni");
  const unnamed = await page.locator("button, input, select, textarea").evaluateAll((all) =>
    all.filter((one) => !(one.getAttribute("aria-label") || one.textContent?.trim() || (one as HTMLInputElement).labels?.length)).map((one) => one.outerHTML.slice(0, 90)));
  expect(unnamed).toEqual([]);
});
