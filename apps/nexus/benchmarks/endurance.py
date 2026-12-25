"""Somebody reads for a long time while the computer runs out of memory. Real model, own database.

uv run python -m benchmarks.endurance [minutes]

The middle third is spent with most of the free memory taken by another program. At the end NEXUS is restarted and every page and fact is compared.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import httpx
import psycopg
from psycopg.conninfo import make_conninfo

from services.resources import MODEL_RESERVES
from services.settings import settings

HERE, NAME, PORT = Path(__file__).parent, "elsewhere_endurance", 8200
API = f"http://127.0.0.1:{PORT}"
LEAVE = 900  # MB that the other program never touches, of both kinds, so that nothing else on this computer fails
TIGHT = "2400"  # MEMORY_TIGHT_MB, so that NEXUS finds memory very short while there is still that much
HOG = """
import sys, time
sys.path.insert(0, '.')
from services.resources import read_memory
held = []
while (now := read_memory()) and min(now.free, now.reservable - int(sys.argv[1])) > %d + 128 and len(held) < 60:
    held.append(bytearray(b'x' * (64 << 20)))
    time.sleep(0.05)
print(len(held) * 64, flush=True)
while True:  # used now and then, or Windows would move it out of memory
    for block in held:
        block[::4096] = bytes(len(block) // 4096)
    time.sleep(3)
""" % LEAVE


def start(url: str) -> subprocess.Popen:
    process = subprocess.Popen([sys.executable, "-m", "uvicorn", "api.main:app", "--port", str(PORT)],
                               env={**os.environ, "DATABASE_URL": url, "MEMORY_TIGHT_MB": TIGHT}, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    for _ in range(60):
        try:
            if httpx.get(API + "/health", timeout=5).is_success:
                return process
        except httpx.HTTPError:
            time.sleep(0.5)
    raise SystemExit("NEXUS did not start")


def using(pid: int) -> dict:
    """MB set aside by NEXUS (whose first process only starts the real one) and by the largest model runner."""
    out = subprocess.run(["powershell", "-NoProfile", "-Command",
                          f"$n = @({pid}) + @(Get-CimInstance Win32_Process -Filter 'ParentProcessId={pid}' | % ProcessId);"
                          "[int](($n | % { (Get-Process -Id $_).PrivateMemorySize64 } | measure -Sum).Sum/1MB);"
                          "[int]((Get-Process llama-server -ErrorAction SilentlyContinue | measure PrivateMemorySize64 -Maximum).Maximum/1MB)"],
                         capture_output=True, text=True).stdout.split()
    return {"nexus_mb": int(out[0]), "model_mb": int(out[1])}


def main() -> None:
    minutes = float(sys.argv[1]) if len(sys.argv) > 1 else 9
    with psycopg.connect(settings.database_url, autocommit=True) as db:
        db.execute(f"DROP DATABASE IF EXISTS {NAME} WITH (FORCE)")
        db.execute(f"CREATE DATABASE {NAME}")
    url = make_conninfo(settings.database_url, dbname=NAME)
    nexus, hog, steps, failures = start(url), None, [], []
    client = httpx.Client(base_url=API, timeout=60)
    began = time.monotonic()
    clock = lambda: time.monotonic() - began  # noqa: E731

    def note(what: str, seconds: float) -> None:
        memory = client.get("/health").json()["memory"]
        steps.append({"at": round(clock()), "phase": "squeezed" if hog else "normal", "what": what, "seconds": round(seconds, 1),
                      **memory, **using(nexus.pid)})
        print(steps[-1], flush=True)

    def read(universe: str, address: str, source: str | None = None) -> None:
        asked = time.monotonic()
        while True:
            answer = client.post(f"/universes/{universe}/visit", json={"address": address, "source": source})
            if answer.status_code != 202:
                break
        if answer.is_error:
            failures.append((address, answer.text[:200]))
        note(f"{universe} {address}", time.monotonic() - asked)

    def next_link(universe: str) -> tuple[str, str]:
        with psycopg.connect(url) as db:
            return db.execute("""SELECT l.target_address, p.address FROM links l JOIN pages p ON p.id = l.page_id
                                 WHERE p.universe_id = %s AND NOT EXISTS (SELECT 1 FROM pages o WHERE o.universe_id = p.universe_id
                                       AND o.address = l.target_address) ORDER BY p.id DESC, l.target_address LIMIT 1""", (universe,)).fetchone()

    def letter(universe: str, address: str) -> None:
        asked = time.monotonic()
        while (person := client.post(f"/universes/{universe}/inhabitants", json={"address": address})).status_code == 202:
            pass
        lines = client.post(f"/universes/{universe}/inhabitants/{person.json()['id']}/messages",
                            json={"text": f"Letter {rounds}. How is your day, and what does it cost?", "signed": "Ilse"}, timeout=300).text.splitlines()
        if "done" not in json.loads(lines[-1]):
            failures.append((address, lines[-1]))
        note(f"letter to {person.json()['name']}", time.monotonic() - asked)

    def everything() -> list:
        with psycopg.connect(url) as db:
            return db.execute("""SELECT universe_id, 'page', address, md5(html || css || title) FROM pages
                                 UNION ALL SELECT universe_id, 'fact', id::text, md5(statement) FROM facts
                                 UNION ALL SELECT p.universe_id, 'edition', p.address || e.edition, md5(e.html) FROM editions e
                                           JOIN pages p ON p.id = e.page_id
                                 UNION ALL SELECT universe_id, 'person', name, md5(persona::text || summary || visitor) FROM inhabitants
                                 UNION ALL SELECT universe_id, 'event', seq::text, hash FROM happenings
                                 UNION ALL SELECT universe_id, 'message', id::text, md5(text) FROM messages
                                 UNION ALL SELECT universe_id, 'memory', id::text, md5(text) FROM memories ORDER BY 1, 2, 3""").fetchall()

    rounds = 0
    try:
        worlds = ["U-00001"]
        read(worlds[0], "dreambank.uni")
        while clock() < minutes * 60:
            third = clock() / (minutes * 20)
            if 1 <= third < 2 and not hog:
                # If the model is out of memory just now, what it will need to come back is not free to take.
                spare = 0 if client.get("/health").json()["memory"]["model_loaded"] else MODEL_RESERVES
                hog = subprocess.Popen([sys.executable, "-c", HOG, str(spare)], cwd=HERE.parent, stdout=subprocess.PIPE, text=True)
                taken = int(hog.stdout.readline())
                time.sleep(12)
                note(f"another program took {taken} MB", 0)
                asked = time.monotonic()  # a universe found while memory is short
                signal = client.post("/signals", json={"wish": "an island where bells are illegal"}).json()
                while signal["state"] == "seeking":
                    time.sleep(1)
                    signal = client.get(f"/signals/{signal['id']}").json()
                if signal["state"] != "found":
                    failures.append(("genesis", signal["problem"]))
                else:
                    worlds.append(signal["universe_id"])
                    read(worlds[1], client.get(f"/universes/{worlds[1]}").json()["entry_address"])
                note(f"universe {signal['state']}", time.monotonic() - asked)
            elif third >= 2 and hog:
                hog.kill()
                hog = None
                time.sleep(6)
                note("memory given back", 0)
            if hog and hog.poll() is not None:
                raise SystemExit("The other program ended, so this proves nothing.")
            rounds += 1
            universe = worlds[rounds % len(worlds)]
            read(universe, *next_link(universe))
            letter(universe, client.get(f"/universes/{universe}").json()["entry_address"])
            asked = time.monotonic()  # and a year and a half goes by there
            passed = client.post(f"/universes/{universe}/time", json={"skip": 540, "running": False}).json()["passed"]
            note(f"day {passed} of {universe}", time.monotonic() - asked)
            if rounds % 3 == 0:  # reading, not clicking
                time.sleep(32)
                note("after half a minute of reading", 0)
        if hog:
            hog.kill()
        before = everything()
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(nexus.pid)], capture_output=True)
        nexus = start(url)
        same = before == everything()
        crossed = 0
        with psycopg.connect(url) as db:  # anything in one universe that belongs to another
            for table in ("acquaintance", "messages", "memories", "ties"):
                crossed += db.execute(f"SELECT count(*) FROM {table} t JOIN inhabitants i ON i.id = t.inhabitant_id WHERE i.universe_id <> t.universe_id").fetchone()[0]
            crossed += db.execute("SELECT count(*) FROM facts f WHERE made_by IS NOT NULL AND NOT EXISTS (SELECT 1 FROM happenings h"
                                  " WHERE h.universe_id = f.universe_id AND h.seq = f.made_by)").fetchone()[0]
            for table in ("pages", "visits", "facts"):
                other, key = ("sites", "site_id") if table == "pages" else ("pages", "page_id")
                crossed += db.execute(f"SELECT count(*) FROM {table} t JOIN {other} o ON o.id = t.{key} WHERE o.universe_id <> t.universe_id").fetchone()[0]
    finally:
        for process in (hog, nexus):
            if process:
                subprocess.run(["taskkill", "/T", "/F", "/PID", str(process.pid)], capture_output=True)
    summary = {"minutes": round(clock() / 60, 1), "pages": sum(" " in s["what"] and s["what"].startswith("U-") for s in steps),
               "days_passed": sum(540 for s in steps if s["what"].startswith("day ")), "letters": sum(s["what"].startswith("letter") for s in steps), "failures": failures, "same_after_restart": same, "rows_in_the_wrong_universe": crossed,
               "levels": sorted({s["level"] for s in steps}), "least_free_mb": min(s["free_mb"] for s in steps),
               "nexus_mb": [steps[0]["nexus_mb"], steps[-1]["nexus_mb"]], "model_mb_max": max(s["model_mb"] for s in steps)}
    print(summary)
    (HERE / "results" / "endurance.json").write_text(json.dumps({"summary": summary, "steps": steps}, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
