"""Tries the release archive as somebody would who has just downloaded it. Real model, real processes, Windows.

    apps/nexus/.venv/Scripts/python.exe scripts/validate_release.py [zip]

It unpacks into a temporary folder, installs from there, and has a port and a database of its own. The real archive is only looked at,
to show that it is the same afterwards. It ends what it started and removes what it made. Writes dist/validation.json.
"""
import hashlib
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import zipfile
from pathlib import Path

import httpx
import psycopg

ROOT = Path(__file__).resolve().parents[1]
PORT, NAME = 3459, "elsewhere_release_check"
SERVER = "postgresql://elsewhere:elsewhere@127.0.0.1:5432"
SECRET = re.compile(rb"sk-ant-[A-Za-z0-9]{8}|sk-[A-Za-z0-9]{32}|gh[pousr]_[A-Za-z0-9]{20}|github_pat_[A-Za-z0-9]{20}|AKIA[0-9A-Z]{16}|AIza[0-9A-Za-z_-]{30}|xox[bapr]-[0-9A-Za-z-]{10}|hf_[A-Za-z0-9]{30}|-----BEGIN [A-Z ]*PRIVATE KEY-{5}")
PERSONAL = re.compile(rb"C:[\\/]+Users[\\/]+(?!you\b)[A-Za-z0-9_.-]+|[A-Za-z0-9_.+-]+@(?:gmail|outlook|hotmail|yahoo)\.com")
APACHE = "cfc7749b96f63bd31c3c42b5c471bf756814053e847c10f3eb003417bc523d30"  # of https://www.apache.org/licenses/LICENSE-2.0.txt
LOCAL = {"127.0.0.1", "::1"}
results: list[dict] = []


def check(what: str, fine: bool, said: object = "") -> None:
    results.append({"check": what, "ok": bool(fine), "said": said})
    print(f"  {'ok  ' if fine else 'FAIL'}  {what}{f': {said}' if said != '' else ''}", flush=True)


def shell(script: str) -> list[str]:
    return subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True).stdout.split()


def tree(roots: list[int]) -> set[int]:
    pairs = [tuple(map(int, line.split(","))) for line in shell("Get-CimInstance Win32_Process | % { \"$($_.ProcessId),$($_.ParentProcessId)\" }")]
    found, more = set(roots), True
    while more:
        more = {child for child, parent in pairs if parent in found} - found
        found |= more
    return found


def fingerprint(database: str, tables: tuple[str, ...]) -> dict:
    with psycopg.connect(f"{SERVER}/{database}") as db:
        db.read_only = True
        return {table: db.execute(f"SELECT count(*), md5(coalesce(string_agg(t::text, '' ORDER BY t::text), '')) FROM {table} t").fetchone() for table in tables}


KEPT = ("universes", "sites", "facts", "pages", "editions", "links", "visits", "inhabitants", "messages", "happenings", "bookmarks", "findings", "events", "nodes", "connections")


def main() -> None:
    archive = Path(sys.argv[1]) if len(sys.argv) > 1 else next(iter(sorted((ROOT / "dist").glob("elsewhere-*.zip"))))
    free = shutil.disk_usage(tempfile.gettempdir()).free / 1e9
    if free < 1.2:
        sys.exit(f"Only {free:.1f} GB are free. This needs about 0.3 and leaves the rest alone, but that is too close.")
    began, real = time.monotonic(), fingerprint("elsewhere", ("universes", "sites", "facts"))
    data = archive.read_bytes()
    seal = hashlib.sha256(data).hexdigest()
    print(f"\n{archive.name}\nsha256 {seal}\n")

    # The file
    check("the checksum is the one in SHA256SUMS", f"{seal}  {archive.name}" in (archive.parent / "SHA256SUMS").read_text().splitlines())
    folder = Path(tempfile.mkdtemp(prefix="elsewhere-release-"))
    with zipfile.ZipFile(archive) as packed:
        names = packed.namelist()
        top = names[0].split("/")[0]
        check("everything is in one folder, and nothing points out of it", all(name.startswith(f"{top}/") and ".." not in name for name in names), f"{len(names)} files")
        texts = {name.partition("/")[2]: packed.read(name) for name in names}
        packed.extractall(folder)
    home = folder / top
    check("no secrets", not (found := [name for name, text in texts.items() if SECRET.search(text)]), found or "")
    check("nothing personal", not (found := [name for name, text in texts.items() if PERSONAL.search(text) and name != "THIRD_PARTY_NOTICES.md"]), found or "authors in the notices aside")
    check("no settings, logs, backups or databases of anybody", not (found := [name for name in texts if re.search(r"(^|/)(\.env|\.run|backups|\.venv|\.vectors|node_modules)(/|$)", name)]), found or "")
    differs = [name for name, text in texts.items() if not name.startswith("apps/browser/out/") and name != "sbom.cdx.json" and
               text.replace(b"\r\n", b"\n") != subprocess.run(["git", "show", f"HEAD:{name}"], cwd=ROOT, capture_output=True).stdout.replace(b"\r\n", b"\n")]
    check("all of it is what the last commit has", not differs, differs or subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip())
    for name in ("LICENSE", "THIRD_PARTY_NOTICES.md", "sbom.cdx.json", "README.md", "CHANGELOG.md", "docs/installation.md", "docs/known-limitations.md"):
        whole = name != "LICENSE" or hashlib.sha256(texts.get(name, b"")).hexdigest() == APACHE
        check(f"{name} is in it", name in texts and whole, "Apache 2.0, word for word" if name == "LICENSE" and whole else "")

    env = {**os.environ, "ELSEWHERE_PORT": str(PORT), "DATABASE_URL": f"{SERVER}/{NAME}"}
    for name in ("NEXUS_FAKE_MODEL", "OLLAMA_BASE_URL", "BACKUPS", "ELSEWHERE_RUN"):
        env.pop(name, None)
    http, outside, stopping = httpx.Client(base_url=f"http://localhost:{PORT}", timeout=120, trust_env=False), set(), threading.Event()

    def command(name: str, *words: str) -> tuple[int, str, float]:
        started = time.monotonic()
        done = subprocess.run(["cmd", "/c", f".\\{name}", *words], cwd=home, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8", errors="replace")
        return done.returncode, done.stdout + done.stderr, round(time.monotonic() - started, 1)

    def state() -> dict:
        return json.loads((home / ".run" / "launcher.json").read_text(encoding="utf-8"))

    def pids() -> set[int]:
        now = state()
        return tree([now["supervisor"]["pid"], *(child["pid"] for child in now["children"])])

    def ask(path: str, body: dict | None = None) -> dict:
        while True:
            answer = http.post(path, json=body) if body is not None else http.get(path)
            answer.raise_for_status()
            if answer.status_code != 202 or "writing" not in answer.json():
                return answer.json()

    def watch() -> None:
        """Every address outside this computer that anything of ours is connected to."""
        while not stopping.wait(2):
            try:
                ids = ",".join(map(str, pids()))
                outside.update(shell(f"Get-NetTCPConnection -EA SilentlyContinue | ? {{ $_.OwningProcess -in @({ids}) -and $_.State -ne 'Listen' -and $_.RemoteAddress -notin '127.0.0.1','::1','0.0.0.0','::' }} | % {{ \"$($_.RemoteAddress):$($_.RemotePort)\" }}"))
            except (OSError, ValueError, KeyError):
                pass

    with psycopg.connect(f"{SERVER}/postgres", autocommit=True) as db:
        db.execute(f"DROP DATABASE IF EXISTS {NAME} WITH (FORCE)")
        db.execute(f"CREATE DATABASE {NAME}")
    try:
        # Installing
        code, said, _ = command("elsewhere-start.cmd", "--no-window")
        check("started before it is installed, it says what to do", code and "elsewhere-install.cmd" in said)
        started = time.monotonic()
        done = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "scripts/install.ps1", "-Yes", "-NoShortcut"], cwd=home, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True, errors="replace")
        check("it installs", done.returncode == 0 and "Everything is there" in done.stdout, f"{time.monotonic() - started:.0f} s, with uv, Docker and Ollama here already")

        # Starting
        code, said, took = command("elsewhere-start.cmd", "--no-window")
        check("it starts", code == 0 and "Ready at" in said, f"{took} s" if code == 0 else said[-500:])
        threading.Thread(target=watch, daemon=True).start()
        for _ in range(30):
            if (system := ask("/system"))["model"]["state"] == "ready":
                break
            time.sleep(1)
        check("with the real model", system["model"]["provider"] == "ollama" and system["model"]["state"] == "ready", f"{system['settings']['model']}, Ollama {system['model']['version']}")
        check("and the right version", f"elsewhere-{system['version']}" == top, system["version"])
        check("the interface is served", "<title>ELSEWHERE</title>" in http.get("/").text and "default-src 'none'" in http.get("/").headers["content-security-policy"])

        # Who can reach it
        ids = ",".join(map(str, pids()))
        listening = shell(f"Get-NetTCPConnection -State Listen | ? {{ $_.OwningProcess -in @({ids}) }} | % {{ \"$($_.LocalAddress)|$($_.LocalPort)\" }}")
        check("everything of it listens on this computer only", listening and all(line.split("|")[0] in LOCAL for line in listening), sorted(set(listening)))
        bound = subprocess.run(["docker", "port", "elsewhere-archive-1"], capture_output=True, text=True).stdout.split("->")[-1].strip()
        check("and so does the database", bound.startswith("127.0.0.1:"), bound)
        own = {line for line in shell("Get-NetIPAddress -AddressFamily IPv4 | % IPAddress") if not line.startswith(("127.", "169.254."))}
        open_ = []
        for address in own:
            for port in {PORT, state()["ollama_port"], 5432}:
                with socket.socket() as probe:
                    probe.settimeout(1.5)
                    if probe.connect_ex((address, port)) == 0:
                        open_.append(f"{address}:{port}")
        check("none of it answers at this computer's addresses in a network", own and not open_, open_ or f"{len(own)} addresses tried")
        check("a foreign name and a foreign website are refused", http.get("/universes", headers={"host": "evil.example"}).status_code == 421 and http.post("/archive/backup", headers={"origin": "https://evil.example"}).status_code == 403)

        # Using it
        dreams = "/universes/U-00001"
        started = time.monotonic()
        page = ask(f"{dreams}/visit", {"address": "dreambank.uni"})
        check("the model writes a page", len(page["html"]) > 1500 and "Placeholder" not in page["title"], f"{page['title']!r}, {time.monotonic() - started:.0f} s, with loading the model")
        started, signal = time.monotonic(), http.post("/signals", json={"wish": "an archipelago where every island keeps a different hour"}).json()
        for tries in range(1, 4):
            while (signal := ask(f"/signals/{signal['id']}"))["state"] == "seeking":
                time.sleep(1)
            if signal["state"] == "found" or tries == 3:
                break
            signal = http.post(f"/signals/{signal['id']}/again", json={}).json()
        place = signal["universe_id"]
        check("a world is found", signal["state"] == "found", f"{next((one['name'] for one in ask('/universes') if one['id'] == place), signal['problem'])!r}, {time.monotonic() - started:.0f} s, asked {tries} time{'s' if tries > 1 else ''}")
        at = f"/universes/{place}"
        entry = ask(at)["entry_address"]
        there = ask(f"{at}/visit", {"address": entry})
        check("and has a page of its own", len(there["html"]) > 1500, repr(there["title"]))
        person = ask(f"{at}/inhabitants", {"address": entry})
        lines = http.post(f"{at}/inhabitants/{person['id']}/messages", json={"text": "Good evening. What hour do you keep there?", "signed": "Ilse"}).text.splitlines()
        check("somebody answers a letter", "done" in json.loads(lines[-1]), f"{person['name']}: {json.loads(lines[-1]).get('done', {}).get('text', '')[:90]!r}")
        ask(f"{at}/time", {"skip": 400})
        ask(f"{at}/bookmarks", {"address": entry})
        check("search finds the page", any(one["address"] == "dreambank.uni" for one in ask(f"{dreams}/search", {"query": page["title"]})["results"]))
        check("time passes", len(ask(f"{at}/chronicle")["events"]) > 5)

        # Falling over
        nexus = next(child for child in state()["children"] if child["name"] == "nexus")
        subprocess.run(["taskkill", "/PID", str(nexus["pid"]), "/T", "/F"], capture_output=True)
        started = time.monotonic()
        while time.monotonic() - started < 40:
            now = next(child for child in state()["children"] if child["name"] == "nexus")
            if now["pid"] != nexus["pid"] and state()["said"] == "ready":
                break
            time.sleep(0.3)
        check("NEXUS is back by itself after being ended by force", now["pid"] != nexus["pid"], f"{time.monotonic() - started:.0f} s")

        # Closing and opening
        before, mine = fingerprint(NAME, KEPT), pids()
        code, said, took = command("elsewhere-stop.cmd", "--keep-archive")
        check("it closes", code == 0 and "has stopped" in said, f"{took} s")
        left = {int(line) for line in shell("Get-Process | % Id")} & mine
        check("and leaves nothing running", not left and not listening_on(PORT), sorted(left) or "")
        code, said, took = command("elsewhere-start.cmd", "--no-window")
        check("it opens again", code == 0, f"{took} s")
        check("with every row the same", fingerprint(NAME, KEPT) == before)
        check("and the page as it was", ask(f"{dreams}/visit", {"address": "dreambank.uni"})["html"] == page["html"] and ask(f"{at}/visit", {"address": entry})["html"] == there["html"])

        # Backups
        before = fingerprint(NAME, KEPT)
        made = ask("/archive/backup", {})
        checked = ask("/archive/check", {"name": made["name"]})
        check("a backup is made and is whole", checked["universes"] == 2 and checked["pages"] == 2 and (home / "backups" / made["name"]).is_file(), f"{made['rows']} rows, {made['bytes'] / 1000:.0f} KB")
        ask(f"{dreams}/bookmarks", {"address": "dreambank.uni"})
        ask(f"{at}/time", {"skip": 90})
        check("things have changed since", fingerprint(NAME, KEPT) != before)
        refused = http.post("/archive/restore", json={"name": made["name"], "confirm": "no"}).status_code
        done = ask("/archive/restore", {"name": made["name"], "confirm": made["name"]})
        check("it is not put back without being confirmed", refused == 400)
        check("put back, every row is as it was", fingerprint(NAME, KEPT) == before)
        check("what was there is set aside", [one["name"] for one in ask("/archive")["set_aside"]] == [done["set_aside"]] and fingerprint(done["set_aside"], ("bookmarks",))["bookmarks"][0] == 2)
        ask("/archive/set-aside/remove", {"name": done["set_aside"], "confirm": done["set_aside"]})
        parcel = http.get(f"{at}/export").content
        check("a world can be packed, and is not taken in twice", http.post("/archive/import", content=parcel).status_code == 409, f"{len(parcel) / 1000:.0f} KB")
        check("nor is nonsense", http.post("/archive/import", content=b"PK nonsense").status_code == 422)
        stopping.set()
        check("nothing was connected to anywhere outside", not outside, sorted(outside) or "looked every two seconds")
        mine = pids()
        command("elsewhere-stop.cmd", "--keep-archive")
        check("closed at the end", not {int(line) for line in shell("Get-Process | % Id")} & mine)
    finally:
        stopping.set()
        if (home / ".run" / "launcher.json").is_file():
            command("elsewhere-stop.cmd", "--keep-archive")
        with psycopg.connect(f"{SERVER}/postgres", autocommit=True) as db:
            for (name,) in db.execute("SELECT datname FROM pg_database WHERE starts_with(datname, %s)", (NAME,)).fetchall():
                db.execute(f'DROP DATABASE "{name}" WITH (FORCE)')
        shutil.rmtree(folder, ignore_errors=True)
    check("the real archive, and the Dream Economy in it, is the same", fingerprint("elsewhere", ("universes", "sites", "facts")) == real, f"{real['facts'][0]} facts")
    bad = [one for one in results if not one["ok"]]
    (ROOT / "dist" / "validation.json").write_text(json.dumps({"archive": archive.name, "sha256": seal, "checks": len(results), "failed": [one["check"] for one in bad], "seconds": round(time.monotonic() - began), "results": results}, indent=1) + "\n", encoding="utf-8")
    print(f"\n{len(results) - len(bad)} of {len(results)} in {time.monotonic() - began:.0f} s\n")
    sys.exit(bool(bad))


def listening_on(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(1)
        return probe.connect_ex(("127.0.0.1", port)) == 0


if __name__ == "__main__":
    main()
