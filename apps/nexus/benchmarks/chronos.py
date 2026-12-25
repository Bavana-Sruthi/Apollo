"""How long time takes. Own database, scratch universes only.

uv run python -m benchmarks.chronos time       one day, one month, one year and ten years, without a model
uv run python -m benchmarks.chronos model      what the model adds: developments, editions, reports, people. Real model
"""
import json
import statistics
import sys
import time
import tracemalloc
from datetime import datetime, timedelta, timezone

import psycopg
from psycopg.conninfo import make_conninfo

from benchmarks.oracle import HERE
from engines.canon.rules import checks
from engines.chronos import simulate
from engines.chronos.engine import BETWEEN, Chronos, Lawful
from engines.chronos.world import setting
from engines.echo.engine import Echo
from engines.oracle.engine import Oracle
from engines.weaver.engine import Weaver
from services.archive import Archive
from services.llm import create_model
from services.meaning import meaning
from services.resources import read_memory
from services.sanitize import read
from services.settings import settings

NAME = "elsewhere_time"
SPANS = {"one day": 1, "one month": 30, "one year": 365, "ten years": 3650}


class Forbidden:
    def ask(self, *_):
        raise AssertionError("time must not need the model")

    tell = ask


class Watch:
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)

    def __call__(self):
        return self.now


def open_archive() -> Archive:
    with psycopg.connect(settings.database_url, autocommit=True) as db:
        db.execute(f"DROP DATABASE IF EXISTS {NAME} WITH (FORCE)")
        db.execute(f"CREATE DATABASE {NAME}")
    archive = Archive(make_conninfo(settings.database_url, dbname=NAME))
    archive.open()
    return archive


def scratch(archive: Archive, number: int) -> dict:
    """A copy of the Dream Economy, or of a universe GENESIS once found."""
    if number % 2 == 0:
        world = archive.universe("U-00001")
        world["genesis"]["checks"] = checks(world)
        facts = [(f["subject"], f["attribute"], f["value"], f["statement"]) for f in archive.first_facts("U-00001")]
        row, sites = {**world, "id": f"U-9{number:04}", "seed": 90000 + number}, [{**site, "style_notes": ""} for site in archive.sites("U-00001")]
    else:
        found = [r for r in json.loads((HERE / "results" / "genesis.json").read_text(encoding="utf-8")) if "genesis" in r]
        one = found[number // 2 % len(found)]
        facts = [(p["name"], "known as", p["role"], f"{p['name']}: {p['role']}.") for p in one["genesis"]["people"]]
        for line in one["genesis"]["checks"]["always"][1:]:
            thing, value = line.removeprefix("Usual price, ").rstrip(".").split(": ")
            facts.append((thing, "price", value, line))
        row = {"id": f"U-9{number:04}", "name": one["name"], "tagline": "", "year": one["year"], "seed": 90000 + number, "stability": .5,
               "entry_address": "records.scr", "genesis": one["genesis"]}
        sites = [{"host": "records.scr", "name": "The Records", "description": "Everything on file.", "style_notes": "office."},
                 {"host": "gazette.scr", "name": f"{one['name']} Gazette", "description": "News of the place.", "style_notes": "news."}]
    archive.add_universe(row, sites, facts, "benchmark")
    return archive.universe(row["id"])


def spans() -> None:
    archive, watch, table = open_archive(), Watch(), []
    chronos = Chronos(archive, Forbidden(), 1, watch)
    for name, days in SPANS.items():
        pure, saved, counts, peaks, sizes = [], [], [], [], []
        for n in range(6):
            universe = scratch(archive, len(table) * 6 + n)
            place = setting(universe, archive.first_facts(universe["id"]))
            state = simulate.start(place)
            started = time.perf_counter()
            events = list(simulate.run(place, state, days, allowed=Lawful(universe)))
            pure.append(time.perf_counter() - started)
            chronos.begin(universe)
            watch.now += timedelta(days=days)
            tracemalloc.start()
            started = time.perf_counter()
            chronos.now(universe)
            saved.append(time.perf_counter() - started)
            peaks.append(tracemalloc.get_traced_memory()[1])
            tracemalloc.stop()
            watch.now -= timedelta(days=days)
            counts.append(sum(event["weight"] > 0 for event in events))
            sizes.append(len(json.dumps(archive.clock(universe["id"])["state"])))
            assert [event["hash"] for event in archive.happenings(universe["id"], least=0, limit=None)] == [event["hash"] for event in events]
            chronos.set(universe, running=False)
        table.append({"span": name, "days": days, "simulate_ms": round(statistics.median(pure) * 1000, 1), "with_saving_ms": round(statistics.median(saved) * 1000),
                      "slowest_ms": round(max(saved) * 1000), "events": statistics.median(counts), "peak_mb": round(max(peaks) / 1e6, 1),
                      "state_kb": round(max(sizes) / 1000, 1)})
        print(table[-1], flush=True)
    # Two years looked at every day, then eight at once.
    universe = scratch(archive, 98)
    chronos.begin(universe)
    waits = []
    for _ in range(730):
        watch.now += timedelta(days=1)
        started = time.perf_counter()
        chronos.now(universe)
        waits.append(time.perf_counter() - started)
    watch.now += timedelta(days=8 * 365)
    chronos.now(universe)
    idle = []
    for _ in range(200):
        started = time.perf_counter()
        chronos.now(universe)
        idle.append(time.perf_counter() - started)
    oracle = Oracle(archive, Forbidden(), meaning())
    started = time.perf_counter()
    while oracle.search(chronos.now(universe), "shortage of bread")["indexing"]:
        pass
    indexed = time.perf_counter() - started
    searches = [oracle.search(chronos.now(universe), query)["seconds"] for query in ("latest news", "shortage of bread", "who became governor", "accident", "new rule") * 6]
    with archive.pool.connection() as db:
        size = db.execute("SELECT sum(pg_column_size(h.*)) b, count(*) n FROM happenings h WHERE universe_id = %s", (universe["id"],)).fetchone()
        calls = db.execute("SELECT count(*) n FROM model_calls").fetchone()["n"]
    summary = {"day_by_day_median_ms": round(statistics.median(waits) * 1000, 1), "day_by_day_slowest_ms": round(max(waits) * 1000),
               "nothing_due_ms": round(statistics.median(idle) * 1000, 1), "verified": chronos.verify(universe), "history_kb": round(int(size["b"]) / 1000),
               "indexing_ten_years_s": round(indexed, 1), "search_ms": round(statistics.median(searches) * 1000), "model_calls": calls}
    print(summary)
    (HERE / "results" / "chronos.json").write_text(json.dumps({"spans": table, "after": summary}, indent=1), encoding="utf-8")
    archive.close()


def with_model() -> None:
    archive, watch = open_archive(), Watch()
    model = create_model(settings, archive)
    chronos, log = Chronos(archive, model, 1, watch), {"developments": [], "model_mb_free": []}
    weaver, oracle = Weaver(archive, model, "content"), Oracle(archive, model, meaning())
    asked = []
    objection = chronos.objection

    def listen(universe, thing, recent):
        why = objection(universe, thing, recent)
        asked.append((thing.statement, why))
        return why

    chronos.objection = listen
    first = None
    for n in (0, 1, 3):
        universe = scratch(archive, n)
        chronos.begin(universe)
        if n == 0:
            first, _ = weaver.visit(chronos.now(universe), "dreamwatch.uni")
        watch.now += timedelta(days=400)
        for _ in range(3):
            asked.clear()
            started = time.monotonic()
            event = chronos.imagine(chronos.now(universe))
            log["developments"].append({"universe": universe["name"], "seconds": round(time.monotonic() - started, 1), "kept": event and event["statement"],
                                        "cause": event and event["cause"], "refused": [one for one in asked if one[1]]})
            print(log["developments"][-1], flush=True)
            watch.now += timedelta(days=BETWEEN)
    universe = archive.universe("U-90000")
    now = chronos.now(universe)
    page = archive.page(universe["id"], "dreamwatch.uni")
    log["since"] = chronos.since(now, page)
    started = time.monotonic()
    after = weaver.rewrite(now, "dreamwatch.uni", 1)
    log["edition"] = {"seconds": round(time.monotonic() - started, 1), "before": read(first["html"])[1][:700], "after": read(after["html"])[1][:1200]}
    print("\nSINCE", log["since"], "\nAFTER", log["edition"]["after"], log["edition"]["seconds"])
    report = next(r for r in oracle.search(now, "latest news")["results"] if not r["opened"])
    started = time.monotonic()
    article, _ = weaver.visit(now, report["address"])
    log["report"] = {"seconds": round(time.monotonic() - started, 1), "promised": "".join(p["text"] for p in report["excerpt"]), "written": read(article["html"])[1][:900]}
    print("\nREPORT", log["report"])
    echo = Echo(archive, model, meaning())
    person = echo.meet(now, after, None)
    log["letters"] = []
    for text in ("What is the news where you are?", "What happened to the price of bread this year?"):
        archive.add_message(now["id"], person["id"], True, text, "Ilse")
        started = time.monotonic()
        log["letters"].append({"asked": text, "said": echo.answer(now, person["id"], lambda _: None)["text"], "seconds": round(time.monotonic() - started, 1)})
        print("\nLETTER", person["name"], log["letters"][-1])
    log["verified"] = [chronos.verify(archive.universe(f"U-9{n:04}")) for n in (0, 1, 3)]
    log["free_mb"] = read_memory().free
    del log["model_mb_free"]
    print(log["verified"])
    (HERE / "results" / "chronos-model.json").write_text(json.dumps(log, indent=1, ensure_ascii=False), encoding="utf-8")
    archive.close()


if __name__ == "__main__":
    {"time": spans, "model": with_model}[sys.argv[1]]()
