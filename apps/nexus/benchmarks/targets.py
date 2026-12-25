"""ELSEWHERE as it is started by somebody, measured against the targets of docs/polaris-spec.md. Real model.

uv run python -m benchmarks.targets [fast]        `fast` leaves out everything that needs the model

It has a port, a folder and a database of its own, and ends only what it started.
"""
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
import psycopg

from benchmarks.anomaly import scratch
from benchmarks.oracle import HERE
from services.archive import Archive
from services.settings import ROOT, settings

NAME, MANY, PORT = "elsewhere_targets", "elsewhere_targets_many", 3456
AT = f"http://localhost:{PORT}"
LAUNCHER = ROOT / "apps" / "launcher" / "elsewhere.py"


def url(name: str) -> str:
    return settings.database_url.rpartition("/")[0] + f"/{name}"


def middle(took: list[float]) -> dict:
    took = sorted(took)
    return {"median": round(statistics.median(took), 3), "p95": round(took[int(0.95 * (len(took) - 1))], 3), "worst": round(took[-1], 3), "of": len(took)}


def footprint(state: dict) -> dict:
    """MB that belong to each part alone, processor time, and the graphics card."""
    ids = {"launcher": state["supervisor"]["pid"], **{child["name"]: child["pid"] for child in state["children"]}}
    script = "function T($i){$i; Get-CimInstance Win32_Process -Filter \"ParentProcessId=$i\"|? Name -in 'python.exe','python3.12.exe','llama-server.exe'|? ProcessId -notin @(OTHERS)|%{T $_.ProcessId}};" + ";".join(
        f"$p=Get-Process -Id @(T {pid}) -EA SilentlyContinue; '{name}|'+[int](($p|measure PrivateMemorySize64 -Sum).Sum/1MB)+'|'+[int](($p|measure WorkingSet64 -Sum).Sum/1MB)+'|'+[math]::Round(($p|measure CPU -Sum).Sum,1)"
        for name, pid in ids.items()).replace("OTHERS", ",".join(map(str, ids.values())))
    out = {}
    for line in subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True).stdout.split():
        name, private, working, cpu = line.split("|")
        out[name] = {"private_mb": int(private), "working_set_mb": int(working), "cpu_seconds": float(cpu.replace(",", "."))}
    stats = subprocess.run(["docker", "stats", "--no-stream", "--format", "{{.MemUsage}}|{{.CPUPerc}}", "elsewhere-archive-1"], capture_output=True, text=True).stdout.strip()
    gpu = httpx.get(f"{AT}/system", timeout=30).json()["computer"]["gpu"]
    return {**out, "postgresql": stats.replace(" ", ""), "graphics_card_mb": gpu and gpu["used_mb"], "graphics_card_busy_percent": gpu and gpu["busy_percent"]}


def main() -> None:
    fast, folder, result = "fast" in sys.argv, Path(tempfile.mkdtemp(prefix="elsewhere-targets-")), {}
    env = {**os.environ, "ELSEWHERE_RUN": str(folder), "ELSEWHERE_PORT": str(PORT), "BACKUPS": str(folder / "shelf"), "PREFETCH_PAGES": "0"}
    with psycopg.connect(settings.database_url, autocommit=True) as db:
        for name in (NAME, MANY):
            db.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
            db.execute(f"CREATE DATABASE {name}")
    http = httpx.Client(base_url=AT, timeout=120)

    def launch(name: str) -> float:
        started = time.perf_counter()
        done = subprocess.run([sys.executable, str(LAUNCHER), "start", "--no-window"], env={**env, "DATABASE_URL": url(name)}, capture_output=True, text=True, encoding="utf-8")
        if done.returncode:
            raise SystemExit(done.stdout + done.stderr)
        return round(time.perf_counter() - started, 1)

    def halt() -> None:
        print(subprocess.run([sys.executable, str(LAUNCHER), "stop", "--keep-archive"], env=env, capture_output=True, text=True, encoding="utf-8").stdout.strip())

    def ask(path: str, body: dict | None = None) -> dict:
        """The answer, however often it takes to wait for it."""
        while True:
            answer = http.post(path, json=body) if body is not None else http.get(path)
            answer.raise_for_status()
            if answer.status_code != 202 or "writing" not in answer.json():
                return answer.json()

    def timed(act, times: int = 1) -> dict:
        took = []
        for _ in range(times):
            started = time.perf_counter()
            act()
            took.append(time.perf_counter() - started)
        return middle(took)

    def note(what: str, value) -> None:
        result[what] = value
        print(f"{what}: {json.dumps(value)}", flush=True)
        (HERE / "results" / f"targets{'-fast' if fast else ''}.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")

    try:
        # A thousand realities, which open themselves to each other over HTTP like any other.
        store = Archive(url(MANY))
        store.open()
        ids = scratch(store, 999)
        store.close()
        note("started, archive running, s", launch(MANY))
        for place in ids:
            http.post(f"/universes/{place}/unseal").raise_for_status()
        note("atlas of 1000, s", timed(lambda: ask("/multiverse"), 20))
        note("list of 1000, s", timed(lambda: ask("/universes"), 20))
        halt()

        note("started again, s", launch(NAME))
        state = json.loads((folder / "launcher.json").read_text(encoding="utf-8"))
        note("at rest", footprint(state))
        dreams = "/universes/U-00001"
        if fast:
            return
        note("first page, with loading the model, s", timed(lambda: ask(f"{dreams}/visit", {"address": "dreambank.uni"})))
        addresses = iter(["nightmarket.uni", "insomnia.club", "sleepedia.uni/great-insomnia", "dreamwatch.uni"])
        note("new page, s", timed(lambda: ask(f"{dreams}/visit", {"address": next(addresses)}), 4))
        note("while writing", footprint(state))
        note("known page, s", timed(lambda: ask(f"{dreams}/visit", {"address": "dreambank.uni"}), 40))
        note("search, s", timed(lambda: ask(f"{dreams}/search", {"query": "nightmare disposal"}), 40))
        person = ask(f"{dreams}/inhabitants", {"address": "dreambank.uni"})
        first, whole = [], []
        for text in ("Good evening. What do you do all day?", "What does the lull rate stand at?", "Is there anybody you miss?", "What is the weather like?", "Whom do you distrust?"):
            started, heard = time.perf_counter(), None
            with http.stream("POST", f"{dreams}/inhabitants/{person['id']}/messages", json={"text": text}) as answer:
                for line in answer.iter_lines():
                    if heard is None and '"piece"' in line:
                        heard = time.perf_counter() - started
            first.append(heard or 99)
            whole.append(time.perf_counter() - started)
        note("first words of an answer, s", middle(first))
        note("whole answer, s", middle(whole))
        found = []
        for wish in ("a country where every shadow has to be registered", "a town that votes on the weather", "somewhere silence is sold by the metre"):
            started, tries = time.perf_counter(), 1
            signal = http.post("/signals", json={"wish": wish}).json()
            while signal["state"] != "found":
                time.sleep(0.5)
                signal = ask(f"/signals/{signal['id']}")
                if signal["state"] == "lost":
                    print("  lost:", signal["problem"], flush=True)
                    if tries == 3:
                        break
                    tries, signal = tries + 1, http.post(f"/signals/{signal['id']}/again", json={}).json()
            found.append({"wish": wish, "state": signal["state"], "tries": tries, "seconds": round(time.perf_counter() - started, 1), "name": next((u["name"] for u in ask("/universes") if u["id"] == signal["universe_id"]), None)})
        note("universes", found)
        place = next(u["id"] for u in ask("/universes") if u["id"] != "U-00001")
        note("ten years, s", timed(lambda: ask(f"/universes/{place}/time", {"skip": 3650})))
        note("afterwards", footprint(state))
        note("backup, s", timed(lambda: ask("/archive/backup", {}), 3))
        note("size", {"database_mb": round(ask("/archive")["bytes"] / 1e6, 1), "backup_mb": round(ask("/archive")["backups"][0]["bytes"] / 1e6, 2)})
    finally:
        halt()
        with psycopg.connect(settings.database_url, autocommit=True) as db:
            for name in (NAME, MANY):
                db.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")


if __name__ == "__main__":
    main()
