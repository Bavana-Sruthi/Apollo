"""ELSEWHERE without an internet, while this computer keeps its own.

uv run python -m benchmarks.sealed        needs: docker compose --profile docker build nexus

NEXUS runs in a Docker network that has no way out. A relay joins that network to exactly two
things on this computer: PostgreSQL and Ollama. NEXUS must fail to reach the internet, or the test is
void. Ollama itself runs outside, so whatever it and its runner are connected to is watched instead.
Real model, own database. `e2e/offline.mjs` is the test with the whole computer disconnected.
"""
import json
import os
import re
import subprocess
import sys
import threading
import time
from urllib.parse import urlsplit

import httpx
import psycopg
from psycopg.conninfo import make_conninfo

from benchmarks import visitor
from benchmarks.anomaly import scratch
from services.archive import Archive
from services.settings import settings

NAME, NET, IMAGE, PORT = "elsewhere_sealed", "elsewhere-sealed", "elsewhere-nexus", 8300
RELAY = """
import socket, threading
def pump(a, b):
    try:
        while data := a.recv(65536): b.sendall(data)
    except OSError: pass
    for s in (a, b):
        try: s.shutdown(2)
        except OSError: pass
def serve(port, host, target):
    server = socket.create_server(('', port))
    while True:
        near, _ = server.accept()
        try: far = socket.create_connection((host, target))
        except OSError: near.close(); continue
        for pair in ((near, far), (far, near)): threading.Thread(target=pump, args=pair, daemon=True).start()
for way in ((5432, 'host.docker.internal', 5432), (11434, 'host.docker.internal', %d), (8000, 'sealed-nexus', 8000)):
    threading.Thread(target=serve, args=way).start()
"""
OUTSIDE = """
import socket
for at in (('1.1.1.1', 443), ('8.8.8.8', 53), ('huggingface.co', 443), ('ollama.com', 443), ('host.docker.internal', 5432)):
    try: socket.create_connection(at, 4); print('REACHED', at)
    except OSError: pass
print('done')
"""


def docker(*words: str, check: bool = True) -> str:
    done = subprocess.run(["docker", *words], capture_output=True, text=True, encoding="utf-8")
    if check and done.returncode:
        raise SystemExit(done.stderr)
    return done.stdout.strip()


def tidy() -> None:
    docker("rm", "-f", "sealed-nexus", "sealed-relay", check=False)
    docker("network", "rm", NET, check=False)


def watch(port: int, seen: set[str], stop: threading.Event) -> None:
    """Every address outside this computer that Ollama's processes are connected to."""
    script = (f"$o=(Get-NetTCPConnection -State Listen -LocalPort {port}).OwningProcess|select -First 1;"
              "$all=@($o)+@(Get-CimInstance Win32_Process -Filter \"ParentProcessId=$o\"|% ProcessId);"
              "Get-NetTCPConnection -EA SilentlyContinue|? {$_.OwningProcess -in $all -and $_.State -ne 'Listen' -and "
              "$_.RemoteAddress -notin '127.0.0.1','::1','0.0.0.0','::'}|% {\"$($_.RemoteAddress):$($_.RemotePort)\"}")
    while not stop.wait(1):
        seen |= set(subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True).stdout.split())


class Sealed:
    """NEXUS in its sealed network. `client` talks to it."""

    def __init__(self):
        self.ollama = urlsplit(settings.ollama_base_url).port or 11434
        self.client = httpx.Client(base_url=f"http://127.0.0.1:{PORT}", timeout=60)
        self.seen: set[str] = set()
        self.stop = threading.Event()

    def __enter__(self):
        tidy()
        with psycopg.connect(settings.database_url, autocommit=True) as db:
            db.execute(f"DROP DATABASE IF EXISTS {NAME} WITH (FORCE)")
            db.execute(f"CREATE DATABASE {NAME}")
        docker("network", "create", "--internal", NET)
        docker("create", "--name", "sealed-relay", "--add-host", "host.docker.internal:host-gateway", "-p", f"127.0.0.1:{PORT}:8000",
               "--entrypoint", ".venv/bin/python", IMAGE, "-c", RELAY % self.ollama)
        # Ollama answers only to names like this one, so that no website can pretend to be local.
        docker("network", "connect", "--alias", "relay.internal", NET, "sealed-relay")
        docker("start", "sealed-relay")
        docker("run", "-d", "--name", "sealed-nexus", "--network", NET,
               "-e", f"DATABASE_URL=postgresql://elsewhere:elsewhere@relay.internal:5432/{NAME}",
               "-e", "OLLAMA_BASE_URL=http://relay.internal:11434", "-e", "PREFETCH_PAGES=0", "-e", "MULTIVERSE_SEED=11", IMAGE)
        self.ready()
        if "REACHED" in (out := docker("exec", "sealed-nexus", ".venv/bin/python", "-c", OUTSIDE)):
            raise SystemExit(f"The seal is broken: {out}")
        print("sealed: NEXUS cannot reach the internet, nor this computer except through the relay")
        if os.name == "nt":
            threading.Thread(target=watch, args=(self.ollama, self.seen, self.stop), daemon=True).start()
        return self

    def __exit__(self, *_):
        self.stop.set()
        tidy()
        with psycopg.connect(settings.database_url, autocommit=True) as db:
            db.execute(f"DROP DATABASE IF EXISTS {NAME} WITH (FORCE)")

    def ready(self) -> None:
        for _ in range(80):
            try:
                if self.client.get("/health").is_success:
                    return
            except httpx.HTTPError:
                pass
            time.sleep(0.5)
        raise SystemExit(docker("logs", "sealed-nexus", check=False)[-2000:] or "NEXUS did not start")

    def restart(self) -> None:
        docker("restart", "-t", "5", "sealed-nexus")
        self.ready()

    def ask(self, path: str, body: dict | None = None) -> dict | list:
        """The answer, however many times it takes to wait for it."""
        while True:
            answer = self.client.post(path, json=body) if body is not None else self.client.get(path)
            if answer.is_error:
                raise SystemExit(f"{path}: {answer.status_code} {answer.text}\n{docker('logs', '--tail', '15', 'sealed-nexus', check=False)}")
            if answer.status_code != 202 or "writing" not in answer.json():
                return answer.json()


def timed(what: str, act):
    started = time.monotonic()
    result = act()
    print(f"{time.monotonic() - started:6.1f} s  {what}", flush=True)
    return result


def oracle(sealed: Sealed) -> None:
    at = "/universes/U-00001"
    near = timed("a search by meaning", lambda: sealed.ask(f"{at}/search", {"query": "second hand bazaar"}))
    assert near["results"][0]["address"] == "nightmarket.uni", near
    found = timed("looking further out", lambda: sealed.ask(f"{at}/search/further", {"query": "lost umbrellas"}))
    fresh = [result for result in found["results"] if "/" in result["address"]]
    assert fresh and found["reach"] == "done", found
    print("         ", " / ".join(result["title"] for result in fresh))
    page = timed("writing one of them", lambda: sealed.ask(f"{at}/visit", {"address": fresh[0]["address"]}))
    before = sealed.ask(f"{at}/search", {"query": "lost umbrellas"})["results"]
    timed("restarting NEXUS", sealed.restart)
    assert sealed.ask(f"{at}/search", {"query": "lost umbrellas"})["results"] == before
    assert sealed.ask(f"{at}/visit", {"address": page["address"]})["html"] == page["html"]
    assert {"lost umbrellas", "second hand bazaar"} == {past["query"] for past in sealed.ask(f"{at}/searches")}
    print("ORACLE passed: found, written, and the same after a restart")


def echo(sealed: Sealed) -> None:
    at = "/universes/U-00001"

    def write(person: int, text: str) -> str:
        first, started = None, time.monotonic()
        with sealed.client.stream("POST", f"{at}/inhabitants/{person}/messages", json={"text": text, "signed": "Ilse"}) as answer:
            for line in answer.iter_lines():
                said = json.loads(line)
                if "piece" in said and first is None:
                    first = time.monotonic() - started
                assert "problem" not in said, said
        print(f"{time.monotonic() - started:6.1f} s  an answer, its first sentence after {first:.1f} s: {said['done']['text'][:140]}")
        return said["done"]["text"]

    timed("a page", lambda: sealed.ask(f"{at}/visit", {"address": "dreambank.uni"}))
    person = timed("meeting whoever answers for it", lambda: sealed.ask(f"{at}/inhabitants", {"address": "dreambank.uni"}))
    print("         ", person["name"], "-", person["occupation"])
    write(person["id"], "I keep bees on the harbour wall. Do you take honey as a deposit?")
    before = sealed.ask(f"{at}/inhabitants/{person['id']}")
    timed("restarting NEXUS", sealed.restart)
    assert sealed.ask(f"{at}/inhabitants/{person['id']}") == before and len(before["messages"]) == 2
    said = write(person["id"], "It is me again. Do you remember which animals I keep?")
    assert re.search(r"\bbees?\b", said, re.I) and "I keep bees" not in said, said
    print("ECHO passed: met, answered, and remembered after a restart")


def chronos(sealed: Sealed) -> None:
    # The copy of the Dream Economy in this throwaway database, never the real one.
    at = "/universes/U-00001"
    sealed.ask(f"{at}/visit", {"address": "dreamwatch.uni"})
    after = timed("two years passing", lambda: sealed.ask(f"{at}/time", {"skip": 730}))
    assert (after["year"], after["running"]) == (2188, False), after
    before = sealed.ask(f"{at}/chronicle")
    assert len(before["events"]) == 40 and before["more"]
    timed("a development by the model", lambda: sealed.ask(f"{at}/chronicle/further", {}))
    page = sealed.ask(f"{at}/visit", {"address": "dreamwatch.uni"})
    assert page["age"] == 730 and page["since"], page
    fresh = timed("a new edition that knows of it", lambda: sealed.ask(f"{at}/editions", {"address": "dreamwatch.uni", "edition": 1}))
    kept = sealed.ask(f"{at}/chronicle")
    timed("restarting NEXUS", sealed.restart)
    assert sealed.ask(f"{at}/chronicle") == kept and sealed.ask(f"{at}/time")["passed"] == 730
    assert sealed.ask(f"{at}/visit", {"address": "dreamwatch.uni"})["html"] == fresh["html"]
    print("CHRONOS passed: two years lived through, written about, and the same after a restart")


def anomaly(sealed: Sealed) -> None:
    """Six universes that GENESIS once found, opened to each other, and one mystery solved from its words alone."""
    store = Archive(make_conninfo(settings.database_url, dbname=NAME))
    store.open()
    try:
        ids = scratch(store, 6)
    finally:
        store.close()
    for place in ids:
        sealed.ask(f"/universes/{place}/unseal", {})
    dreams = sealed.ask("/universes/U-00001/history")
    before = sealed.ask("/multiverse")
    assert before["signals"] and not before["connections"] and "U-00001" not in before["open"], before

    def write(place: str, person: int, text: str) -> dict:
        said = [json.loads(line) for line in sealed.client.post(f"/universes/{place}/inhabitants/{person}/messages", json={"text": text}).text.splitlines()]
        assert "done" in said[-1], said[-1]
        return said[-1]["done"]

    last = [time.monotonic()]

    def seen(what: str) -> None:
        print(f"{time.monotonic() - last[0]:6.1f} s  {what}", flush=True)
        last[0] = time.monotonic()

    number, hidden = visitor.solve(sealed.ask, write, before["signals"][0], seen)
    print("          it is hidden at", hidden)
    timed("the model tells of the artifact", lambda: sealed.ask(f"/journal/{number}/tell", {}))
    thread = sealed.ask("/journal")["threads"][0]
    print("         ", thread["title"], "-", thread["account"], "-", thread["whisper"])
    kept = sealed.ask("/journal"), sealed.ask("/multiverse")
    timed("restarting NEXUS", sealed.restart)
    assert (sealed.ask("/journal"), sealed.ask("/multiverse")) == kept
    wrong = f"U-{(int(hidden[2:]) + 1) % 100000:05}"
    assert hidden not in json.dumps(kept) and wrong != hidden

    def look() -> dict:
        signal = sealed.client.post("/signals", json={"universe_id": hidden})
        assert signal.status_code == 202, signal.text
        while (heard := sealed.ask(f"/signals/{signal.json()['id']}"))["state"] == "seeking":
            time.sleep(1)
        return heard

    for _ in range(3):  # a small model can lose any signal. A visitor would listen again
        heard = timed("tuning to the hidden reality", look)
        if heard["state"] == "found":
            break
        print("          the signal was lost:", heard["problem"])
    assert heard["state"] == "found", heard
    assert next(one for one in sealed.ask("/journal")["threads"] if one["number"] == number)["opened"] == hidden
    assert any(one["kind"] == "origin" and hidden in (one["a"], one["b"]) for one in sealed.ask("/multiverse")["connections"])
    assert sealed.ask("/universes/U-00001/history") == dreams
    print("ANOMALY passed: solved from its words alone, the same after a restart, and the place it led to is real")


def main() -> None:
    parts = {"oracle": oracle, "echo": echo, "chronos": chronos, "anomaly": anomaly}
    with Sealed() as sealed:
        for name in sys.argv[1:] or parts:
            parts[name](sealed)
        outside = sorted(sealed.seen)
    print(json.dumps({"passed": not outside, "ollama_connected_to": outside}))
    sys.exit(bool(outside))


if __name__ == "__main__":
    main()
