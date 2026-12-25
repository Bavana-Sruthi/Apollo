// Uses the whole application with the real local model and no internet: pages in the Dream
// Economy, a universe found from a wish, and a search in it, which must survive a restart of NEXUS.
//
//   1. npm run build
//   2. disconnect from the internet
//   3. npm run offline
//
// It works in its own database, and refuses to run while the internet is reachable.
// OLLAMA_BASE_URL says which Ollama to use. An argument is a path for a screenshot.
import { execFileSync, spawn } from "node:child_process";
import { once } from "node:events";
import net from "node:net";
import path from "node:path";
import { chromium } from "@playwright/test";

const ROOT = path.resolve(import.meta.dirname, "../../..");
const NEXUS = path.join(ROOT, "apps/nexus");
const PYTHON = path.join(
  NEXUS,
  process.platform === "win32" ? ".venv/Scripts/python.exe" : ".venv/bin/python",
);
const DATABASE = "elsewhere_offline";
const say = (...words) => console.log(new Date().toISOString().slice(11, 19), ...words);

const reachable = (host, port) =>
  new Promise((resolve) => {
    const socket = net.connect({ host, port, timeout: 3000 });
    const end = (answer) => () => {
      socket.destroy();
      resolve(answer);
    };
    socket.on("connect", end(true)).on("error", end(false)).on("timeout", end(false));
  });
const online = async () =>
  (await Promise.all([reachable("1.1.1.1", 443), reachable("8.8.8.8", 53), reachable("ollama.com", 443)])).some(Boolean);

// A rehearsal goes through all of it with the internet still there, to see that the test itself works. It proves nothing else.
const REHEARSAL = process.env.OFFLINE_REHEARSAL === "1";
if (REHEARSAL) say("THIS IS A REHEARSAL. The internet may be there.");
else if (await online()) {
  say("The internet is reachable. Disconnect first.");
  process.exit(2);
} else say("The internet is not reachable.");

const sql = (statement) =>
  execFileSync("docker", ["compose", "exec", "-T", "archive", "psql", "-U", "elsewhere", "-c", statement], { cwd: ROOT, stdio: "pipe" });
sql(`DROP DATABASE IF EXISTS ${DATABASE} WITH (FORCE)`);
sql(`CREATE DATABASE ${DATABASE}`);

const startNexus = () =>
  spawn(PYTHON, ["-m", "uvicorn", "api.main:app", "--port", "8100"], {
    cwd: NEXUS,
    stdio: "ignore",
    env: {
      ...process.env,
      BACKUPS: path.join(ROOT, ".run", "test-shelf"),
      BROWSER_ORIGIN: "http://localhost:8100",
      DATABASE_URL: `postgresql://elsewhere:elsewhere@127.0.0.1:5432/${DATABASE}`,
    },
  });
let nexus = startNexus();
const ready = async () => {
  for (let tries = 0; ; tries++) {
    const up = await Promise.all(["8100/health", "8100"].map((at) => fetch(`http://localhost:${at}`).then((r) => r.ok, () => false)));
    if (up.every(Boolean)) return;
    if (tries > 60) throw new Error("NEXUS or the browser did not start");
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
};
const ask = (at, body) =>
  fetch(`http://localhost:8100${at}`, body && { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(body) })
    .then((answer) => answer.json());

let browser;
try {
  await ready();
  browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 1280, height: 850 } });
  page.setDefaultTimeout(120_000);
  const strangers = new Set();
  page.on("request", (request) => {
    const { protocol, hostname } = new URL(request.url());
    if (protocol.startsWith("http") && hostname !== "localhost") strangers.add(hostname);
  });
  const frame = page.frameLocator("iframe");

  let started = Date.now();
  await page.goto("http://localhost:8100");
  await page.getByLabel("Reality ID or name").fill("u-00001");
  await page.getByRole("button", { name: "Open portal" }).click();
  await frame.locator("h1").waitFor();
  say(`dreambank.uni was written and opened in ${(Date.now() - started) / 1000} s`);
  const first = await frame.locator("body").innerHTML();

  started = Date.now();
  await frame.locator('a[href^="elsewhere://"]:not([href^="elsewhere://dreambank.uni"])').first().click();
  await page.waitForFunction(() => !document.querySelector('input[name="address"]').value.startsWith("dreambank.uni"));
  await frame.locator("h1").waitFor();
  const second = await page.locator('input[name="address"]').inputValue();
  say(`${second} was written and opened in ${(Date.now() - started) / 1000} s`);
  if (process.argv[2]) await page.screenshot({ path: process.argv[2] });

  await page.reload();
  await page.getByRole("button", { name: "Back" }).click();
  await page.waitForFunction(() => document.querySelector('input[name="address"]').value === "dreambank.uni");
  await frame.locator("h1").waitFor();
  if ((await frame.locator("body").innerHTML()) !== first) throw new Error("dreambank.uni changed");
  say("After a reload, dreambank.uni is exactly as it was.");

  // GENESIS, by way of a wish.
  const dreams = JSON.stringify(await ask("/universes/U-00001/history"));
  await page.getByRole("button", { name: "Leave" }).click();
  started = Date.now();
  await page.getByLabel("Reality ID or name").fill("a country where every shadow has to be registered");
  await page.getByRole("button", { name: "Open portal" }).click();
  await page.getByRole("button", { name: "Step through" }).or(page.getByRole("button", { name: "Listen again" })).waitFor({ timeout: 240_000 });
  if (await page.getByRole("button", { name: "Listen again" }).isVisible()) throw new Error("The signal was lost: " + (await page.getByRole("status").innerText()));
  const name = await page.locator("h1").innerText();
  say(`${name} was found in ${(Date.now() - started) / 1000} s`);
  started = Date.now();
  await page.getByRole("button", { name: "Step through" }).click();
  await frame.locator("h1").waitFor();
  const entry = await page.locator('input[name="address"]').inputValue();
  say(`${entry} was written and opened in ${(Date.now() - started) / 1000} s`);
  const there = await frame.locator("body").innerHTML();

  // ORACLE: a search, sites nobody has come across, and one of them opened.
  const bar = page.locator('input[name="address"]');
  const results = page.getByRole("list", { name: "Results" }).getByRole("link");
  const settled = () => page.waitForFunction(() => document.querySelector("main ol") && !document.querySelector("main [role=status]").textContent.trim());
  const world = (await ask("/universes")).find((universe) => universe.id !== "U-00001").id;
  const search = (id, query) => ask(`/universes/${id}/search`, { query });
  const near = await search("U-00001", "marketplace for used dreams");
  if (near.results[0]?.address !== "nightmarket.uni") throw new Error(`Search by meaning found ${JSON.stringify(near.results[0])}`);
  started = Date.now();
  await bar.fill("lost umbrellas");
  await bar.press("Enter");
  await settled();
  const further = page.getByRole("button", { name: "Look further out" });
  if (await further.isVisible()) {
    await further.click();
    await page.getByRole("status").filter({ hasText: "Listening" }).waitFor();
    await settled();
  }
  const titles = await results.allInnerTexts();
  if (!(await search(world, "lost umbrellas")).results.some((result) => !result.opened && result.address !== entry)) throw new Error("ORACLE found nothing new");
  say(`${titles.length} pages about lost umbrellas after ${(Date.now() - started) / 1000} s: ${titles.slice(0, 3).join(" / ")}`);
  if ((await search("U-00001", "lost umbrellas")).results.some((result) => !/\.(uni|club)$/.test(result.address.split("/")[0]))) throw new Error("The search leaked");
  started = Date.now();
  await results.first().click();
  await page.waitForFunction(() => !document.querySelector('input[name="address"]').value.includes(" "));
  await frame.locator("h1").waitFor();
  const lost = await bar.inputValue();
  const umbrellas = await frame.locator("body").innerHTML();
  say(`${lost} was written and opened in ${(Date.now() - started) / 1000} s`);
  const kept = JSON.stringify((await search(world, "lost umbrellas")).results);
  await bar.fill(entry);
  await bar.press("Enter");
  await page.waitForFunction((address) => document.querySelector('input[name="address"]').value === address, entry);
  await frame.locator("h1").waitFor();

  const gone = once(nexus, "exit");
  nexus.kill();
  await gone;
  nexus = startNexus();
  await ready();
  await page.reload();
  await frame.locator("h1").waitFor();
  if ((await page.locator('input[name="address"]').inputValue()) !== entry || (await frame.locator("body").innerHTML()) !== there)
    throw new Error(`${entry} changed`);
  const found = (await ask("/universes")).find((universe) => universe.id !== "U-00001");
  if (found.name !== name || found.pages !== (lost === entry ? 1 : 2)) throw new Error(`${name} is not as it was: ${JSON.stringify(found)}`);
  if (JSON.stringify((await search(world, "lost umbrellas")).results) !== kept) throw new Error("The search finds something else now");
  if (!(await ask(`/universes/${world}/searches`)).some((past) => past.query === "lost umbrellas")) throw new Error("The search was forgotten");
  await bar.fill(lost);
  await bar.press("Enter");
  await page.waitForFunction((address) => document.querySelector('input[name="address"]').value === address, lost);
  await frame.locator("h1").waitFor();
  if ((await frame.locator("body").innerHTML()) !== umbrellas) throw new Error(`${lost} changed`);
  say("The search finds the same pages after the restart, and is remembered.");
  if (JSON.stringify(await ask("/universes/U-00001/history")) !== dreams) throw new Error("The Dream Economy was touched");
  say(`After a restart of NEXUS, ${name} is exactly as it was, and the Dream Economy was not touched.`);
  if (strangers.size) throw new Error(`The browser asked for ${[...strangers]}`);
  if (!REHEARSAL && (await online())) throw new Error("The internet came back during the test");
  say(REHEARSAL ? "The rehearsal went well. This is not a pass: disconnect, and run it again." : "PASSED: still offline, and nothing was requested from anywhere else.");
} catch (error) {
  say("FAILED", error);
  process.exitCode = 1;
} finally {
  await browser?.close();
  nexus.kill();
}
