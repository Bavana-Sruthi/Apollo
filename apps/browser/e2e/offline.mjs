// Uses the whole application with the real local model and no internet.
//
//   1. npx next build     (with NEXT_DIST_DIR=.next-e2e NEXT_PUBLIC_NEXUS_URL=http://localhost:8100)
//   2. disconnect from the internet
//   3. npm run offline
//
// It works in its own database, and refuses to run while the internet is reachable.
import { execFileSync, spawn } from "node:child_process";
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

if (await online()) {
  say("The internet is reachable. Disconnect first.");
  process.exit(2);
}
say("The internet is not reachable.");

const sql = (statement) =>
  execFileSync("docker", ["compose", "exec", "-T", "archive", "psql", "-U", "elsewhere", "-c", statement], { cwd: ROOT, stdio: "pipe" });
sql(`DROP DATABASE IF EXISTS ${DATABASE} WITH (FORCE)`);
sql(`CREATE DATABASE ${DATABASE}`);

const children = [
  spawn(PYTHON, ["-m", "uvicorn", "api.main:app", "--port", "8100"], {
    cwd: NEXUS,
    stdio: "ignore",
    env: {
      ...process.env,
      BROWSER_ORIGIN: "http://localhost:3100",
      DATABASE_URL: `postgresql://elsewhere:elsewhere@127.0.0.1:5432/${DATABASE}`,
    },
  }),
  spawn(process.execPath, ["node_modules/next/dist/bin/next", "start", "-p", "3100"], {
    cwd: path.join(ROOT, "apps/browser"),
    stdio: "ignore",
    env: { ...process.env, NEXT_DIST_DIR: ".next-e2e" },
  }),
];

let browser;
try {
  for (let tries = 0; ; tries++) {
    const up = await Promise.all(["8100/health", "3100"].map((at) => fetch(`http://localhost:${at}`).then((r) => r.ok, () => false)));
    if (up.every(Boolean)) break;
    if (tries > 60) throw new Error("NEXUS or the browser did not start");
    await new Promise((resolve) => setTimeout(resolve, 500));
  }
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
  await page.goto("http://localhost:3100");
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
  if (strangers.size) throw new Error(`The browser asked for ${[...strangers]}`);
  if (await online()) throw new Error("The internet came back during the test");
  say("PASSED: still offline, and nothing was requested from anywhere else.");
} catch (error) {
  say("FAILED", error);
  process.exitCode = 1;
} finally {
  await browser?.close();
  for (const child of children) child.kill();
}
