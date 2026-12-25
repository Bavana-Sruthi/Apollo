import { type ChildProcess, execFileSync, spawn } from "node:child_process";
import { once } from "node:events";
import path from "node:path";
import { expect, type Page, test } from "@playwright/test";

// One mystery, from the first signal to the place it hides, by hand: everything is done in the browser, with what
// the journal says and nothing else. Own database, stand-in model.
const ROOT = path.resolve(__dirname, "../../..");
const NEXUS = path.join(ROOT, "apps/nexus");
const PYTHON = path.join(NEXUS, process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python");
const APP = "http://localhost:8100"; // NEXUS serves the interface itself
const API = "http://localhost:8100";
const DATABASE = "elsewhere_e2e_anomaly";
const ORDER = ["first", "second", "third", "fourth", "fifth"];

type Found = { n: number; stage: number; text: string };
type Thread = { number: number; opened: string | null; found: Found[]; stages: { kind: string; begun: boolean; options: string[]; leads: string[] }[] };

const sql = (statement: string) =>
  execFileSync("docker", ["compose", "exec", "-T", "archive", "psql", "-U", "elsewhere", "-c", statement], { cwd: ROOT, stdio: "pipe" });
const get = (at: string) => fetch(API + at).then((answer) => answer.json());
let nexus: ChildProcess | undefined;

async function startNexus() {
  nexus = spawn(PYTHON, ["-m", "uvicorn", "api.main:app", "--port", "8100"], {
    cwd: NEXUS,
    stdio: "ignore",
    env: {
      ...process.env,
      NEXUS_FAKE_MODEL: "1",
      MULTIVERSE_SEED: "11",
      BACKUPS: path.join(ROOT, ".run", "test-shelf"),
      BROWSER_ORIGIN: APP,
      DATABASE_URL: `postgresql://elsewhere:elsewhere@127.0.0.1:5432/${DATABASE}`,
    },
  });
  await expect.poll(() => fetch(`${API}/health`).then((r) => r.ok, () => false), { timeout: 30_000 }).toBe(true);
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
  execFileSync(PYTHON, ["-m", "benchmarks.anomaly", "people", DATABASE], { cwd: NEXUS, stdio: "pipe" });
  await startNexus();
});
test.afterAll(stopNexus);

/** The five figures, by trying every number against every sentence. */
function solve(said: string): string {
  const at = (word: string) => ORDER.indexOf(word);
  const rules: ((d: number[]) => boolean)[] = [];
  const each = (pattern: RegExp, rule: (found: string[]) => (d: number[]) => boolean) => {
    for (const found of said.matchAll(pattern)) rules.push(rule([...found].slice(1)));
  };
  each(/The five figures come to (\d+)\./g, ([n]) => (d) => d.reduce((x, y) => x + y) === +n);
  each(/The (\w+) figure and the (\w+) come to (\d+)\./g, ([i, j, n]) => (d) => d[at(i)] + d[at(j)] === +n);
  each(/The (\w+) figure is larger than the (\w+) by (\d+)\./g, ([i, j, n]) => (d) => d[at(i)] - d[at(j)] === +n);
  each(/The (\w+) figure is larger than the (\w+)\./g, ([i, j]) => (d) => d[at(i)] > d[at(j)]);
  each(/The (\w+) figure and the (\w+) are the same\./g, ([i, j]) => (d) => d[at(i)] === d[at(j)]);
  each(/The (\w+) figure is odd\./g, ([i]) => (d) => d[at(i)] % 2 === 1);
  each(/The (\w+) figure is even, or nothing\./g, ([i]) => (d) => d[at(i)] % 2 === 0);
  each(/There is a (\d) among/g, ([n]) => (d) => d.includes(+n));
  each(/There is no (\d) among/g, ([n]) => (d) => !d.includes(+n));
  each(/No figure occurs twice\./g, () => (d) => new Set(d).size === 5);
  each(/The (\w+) figure is twice the (\w+), and neither/g, ([i, j]) => (d) => d[at(j)] > 0 && d[at(i)] === 2 * d[at(j)]);
  const possible = [];
  for (let n = 0; n < 100000; n++) {
    const digits = String(n).padStart(5, "0");
    if (rules.every((rule) => rule([...digits].map(Number)))) possible.push(digits);
  }
  expect(possible).toHaveLength(1);
  return `U-${possible[0]}`;
}

async function toDoor(page: Page) {
  const leave = page.getByRole("button", { name: "Leave", exact: true });
  const close = page.getByRole("button", { name: "Close the journal" });
  const back = page.getByRole("button", { name: "Back to the door" });
  const door = page.getByRole("button", { name: "Atlas", exact: true });
  for (let tries = 0; tries < 4; tries++) {
    await expect(leave.or(close).or(back).or(door).first()).toBeVisible();
    if (await leave.isVisible()) await leave.click();
    else if (await close.isVisible()) await close.click();
    else if (await back.isVisible()) await back.click();
    else return;
  }
}

async function lookAt(page: Page, reality: string) {
  await toDoor(page);
  await page.getByRole("button", { name: "Atlas", exact: true }).click();
  await page.getByRole("button", { name: new RegExp(`^Look at .*, ${reality}$`) }).click();
}

async function openJournal(page: Page) {
  await toDoor(page);
  await page.getByRole("button", { name: "Journal", exact: true }).click();
  await expect(page.getByRole("heading", { name: "Things that were in the wrong place" })).toBeVisible();
}

test("a mystery, by hand", async ({ page }) => {
  test.setTimeout(240_000);
  const bar = page.getByRole("combobox", { name: "Address" });
  const inside = page.frameLocator("iframe");
  await page.setViewportSize({ width: 1280, height: 850 });
  await page.goto(APP);
  await page.getByRole("button", { name: "Journal", exact: true }).click();
  await expect(page.getByText("Nothing yet, and there is no need to look.")).toBeVisible();

  // Realities are sealed until somebody decides otherwise.
  await lookAt(page, "U-00002");
  await expect(page.getByText("It is sealed")).toBeVisible();
  await page.getByRole("button", { name: "Let it be reached" }).click();
  await expect(page.getByText("It is sealed")).toHaveCount(0);
  for (const n of [3, 4, 5, 6, 7]) await fetch(`${API}/universes/U-0000${n}/unseal`, { method: "POST" });
  await page.reload();

  const start = (await get("/multiverse")).signals[0];
  await lookAt(page, start);
  await page.getByRole("button", { name: "Listen", exact: true }).click();
  await expect(page.getByRole("button", { name: "It is in your journal" })).toBeVisible();
  await page.screenshot({ path: test.info().outputPath("atlas.png") });
  await page.getByRole("button", { name: "It is in your journal" }).click();

  const number = (await get("/journal")).threads[0].number;
  const thread = async (): Promise<Thread> => (await get("/journal")).threads.find((one: Thread) => one.number === number);
  const followed = new Map<string, number>();
  const used = new Set<string>();
  let hidden = "";
  while (!hidden) {
    const now = await thread();
    const stage = now.stages.at(-1)!;
    const read = [...now.found.map((one) => one.text), ...now.stages.flatMap((one) => one.leads)].join(" ");
    // Being sent to the same place again, later, means going there again.
    const times = new Map<string, number>();
    const way = [...read.matchAll(/(Listen) to (U-\d{5})\.|(Look) at (\S+), (U-\d{5})\.|(Write) to whoever answers at (\S+), (U-\d{5}), and mention the (\w+)\.|(Search) for the (\w+) in (U-\d{5})\./g)].find(
      ([whole]) => {
        times.set(whole, (times.get(whole) ?? 0) + 1);
        return times.get(whole)! > (followed.get(whole) ?? 0);
      },
    );
    if (way) {
      followed.set(way[0], times.get(way[0])!);
      const count = now.found.length;
      const [how, host, place, word] = way[1] ? [way[1], "", way[2], ""] : way[3] ? [way[3], way[4], way[5], ""] : way[6] ? [way[6], way[7], way[8], way[9]] : [way[10], "", way[12], way[11]];
      used.add(how);
      if (how === "Listen") {
        await lookAt(page, place);
        // Other things may be heard there as well.
        for (let tries = 0; tries < 6 && (await thread()).found.length === count; tries++) {
          await page.getByRole("button", { name: "Listen", exact: true }).click();
          await page.waitForTimeout(300);
        }
      } else if (how === "Search") {
        await openJournal(page);
        await page.getByRole("button", { name: place, exact: true }).first().click();
        await bar.fill(`old ${word}`);
        await bar.press("Enter");
        await page.getByRole("region", { name: "No address" }).getByRole("button", { name: "Keep it" }).first().click();
        await expect(page.getByText("It is in your journal now")).toBeVisible();
      } else {
        await openJournal(page);
        await page.getByRole("button", { name: host, exact: true }).first().click();
        await expect(inside.locator("h1")).toHaveText(host);
        if (how === "Look") {
          const fresh = now.found.reduce((all, { n }) => `${all}:not([href="anomaly:${number}.${n}"])`, `a[href^="anomaly:${number}."]`);
          await inside.locator(fresh).first().click();
          await expect(page.getByText("It is in your journal now.")).toBeVisible();
          await page.screenshot({ path: test.info().outputPath("page.png") });
        } else {
          await page.getByRole("region", { name: "People here" }).getByRole("button").first().click();
          await page.locator("textarea").fill(`I am looking for a ${word}.`);
          await page.locator("textarea").press("Control+Enter");
          await expect(page.getByRole("listitem", { name: "Something else was in the envelope" })).toBeVisible();
          await page.screenshot({ path: test.info().outputPath("letter.png") });
        }
      }
      await expect.poll(async () => (await thread()).found.length, { message: way[0] }).toBeGreaterThan(count);
      continue;
    }
    if (stage.kind === "figures") {
      hidden = solve(now.found.map((one) => one.text).join(" "));
      break;
    }
    await openJournal(page);
    for (const option of stage.options) {
      await page.getByRole("button", { name: option, exact: true }).last().click();
      await expect(page.getByText("The ink fades as it dries.").or(page.getByText(`${option}.`, { exact: true })).first()).toBeVisible();
      if ((await thread()).stages.length > now.stages.length) break;
    }
    expect((await thread()).stages.length).toBeGreaterThan(now.stages.length);
  }
  expect([...used].length).toBeGreaterThanOrEqual(3);
  await openJournal(page);
  await expect(page.getByText("Placeholder on the shelf").first()).toBeVisible();
  await page.screenshot({ path: test.info().outputPath("journal.png"), fullPage: true });

  // Whoever knows the figures can tune to it. Nowhere is it written down.
  expect(await page.locator("body").innerText()).not.toContain(hidden);
  await toDoor(page);
  await page.getByLabel("Reality ID or name").fill(hidden);
  await page.getByRole("button", { name: "Open portal" }).click();
  await expect(page.getByRole("button", { name: "Step through" })).toBeVisible();
  await page.getByRole("button", { name: "Back to the chart" }).click();
  await lookAt(page, hidden);
  await expect(page.getByRole("list", { name: "Connections" })).toContainText("One was found by way of the other.");
  await page.screenshot({ path: test.info().outputPath("found.png") });
  await openJournal(page);
  await expect(page.getByText("It answered.")).toBeVisible();
  await page.getByLabel("In your own hand").fill("It was the last one all along.");
  await expect.poll(async () => (await get("/journal")).notes).toBe("It was the last one all along.");

  const kept = JSON.stringify([await get("/journal"), await get("/multiverse")]);
  expect((await get("/multiverse")).open).not.toContain("U-00001");
  await stopNexus();
  await startNexus();
  expect(JSON.stringify([await get("/journal"), await get("/multiverse")])).toBe(kept);
  await page.reload();
  await openJournal(page);
  await expect(page.getByText("It answered.")).toBeVisible();
  await expect(page.getByLabel("In your own hand")).toHaveValue("It was the last one all along.");
});
