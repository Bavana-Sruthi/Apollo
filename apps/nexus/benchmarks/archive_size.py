"""ORACLE in archives much larger than anybody has read their way through. No model, own database.

uv run python -m benchmarks.archive_size [pages ...]        such as 1000 10000

Two universes of the same size hold the same addresses and words, so that any leak between them
would show. The labelled pages of `benchmarks.oracle` are hidden among the others in the first.
"""
import json
import random
import statistics
import sys
import time

import psycopg
from psycopg.conninfo import make_conninfo

from benchmarks.oracle import HERE, lines
from engines.oracle.engine import Oracle
from services.archive import Archive
from services.meaning import meaning
from services.settings import settings

NAME, HERE_ID, THERE_ID = "elsewhere_size", "U-00001", "U-00002"


def filler(count: int) -> list[tuple[str, str, str]]:
    """(address, title, words): plausible pages about everything else, from ten found universes."""
    dice, said = random.Random(7), []
    for row in json.loads((HERE / "results" / "genesis.json").read_text(encoding="utf-8")):
        world = row.get("genesis") or {}
        said += [*world.get("laws", []), *world.get("customs", []), *world.get("technology", []),
                 *(body["role"] for body in world.get("institutions", []) + world.get("people", [])),
                 *(event["event"] for event in world.get("history", []))]
    pages = []
    for n in range(count):
        some = dice.sample(said, 6)
        pages.append((f"site{n % max(count // 12, 1)}.uni/p{n}", " ".join(some[0].split()[:6]).rstrip(".,"), " ".join(some)))
    return pages


def fill(db: psycopg.Connection, universe: str, pages: list[tuple[str, str, str]], mark: str) -> None:
    hosts = sorted({address.partition("/")[0] for address, _, _ in pages})
    with db.cursor() as cursor:
        cursor.executemany("INSERT INTO sites (universe_id, host, name, description) VALUES (%s, %s, %s, '') ON CONFLICT DO NOTHING",
                           [(universe, host, host.partition(".")[0]) for host in hosts])
        cursor.executemany(
            """INSERT INTO pages (universe_id, site_id, address, title, css, html, model)
               SELECT %s, id, %s, %s, '', %s, 'filler' FROM sites WHERE universe_id = %s AND host = %s""",
            [(universe, address, title, f"<p>{words} {mark}</p>", universe, address.partition("/")[0]) for address, title, words in pages])


def measure(count: int) -> dict:
    with psycopg.connect(settings.database_url, autocommit=True) as db:
        db.execute(f"DROP DATABASE IF EXISTS {NAME} WITH (FORCE)")
        db.execute(f"CREATE DATABASE {NAME}")
    archive = Archive(make_conninfo(settings.database_url, dbname=NAME))
    archive.open()
    here = archive.universe(HERE_ID)
    archive.add_universe({**here, "id": THERE_ID, "seed": 2, "name": "The Other Place"}, [], [], "benchmark")
    labelled = [(address, title, words) for address, _, title, words in lines("oracle_pages.txt")]
    with psycopg.connect(archive.url) as db:
        fill(db, HERE_ID, filler(count) + labelled, "hereonly")
        fill(db, THERE_ID, filler(count) + labelled, "thereonly")
    oracle, row = Oracle(archive, None, meaning()), {"pages": count}
    started = time.perf_counter()
    first = oracle.search(here, "warm up")
    row["first_search_s"], waits = round(time.perf_counter() - started, 2), 1
    while first.get("indexing"):
        first, waits = oracle.search(here, "warm up"), waits + 1
    row["indexed_s"], row["searches_until_indexed"] = round(time.perf_counter() - started, 1), waits
    there = archive.universe(THERE_ID)
    while oracle.search(there, "warm up").get("indexing"):
        pass
    ranks, seconds, leaks = [], [], 0
    for query, wanted in lines("oracle_queries.txt") + lines("oracle_queries_held.txt"):
        started = time.perf_counter()
        found = [result["address"] for result in oracle.search(here, query)["results"]]
        seconds.append(time.perf_counter() - started)
        ranks.append(found.index(wanted) + 1 if wanted in found else 0)
    # Every page here says "hereonly" and none says "thereonly".
    leaks += len(oracle.search(here, '"thereonly"')["results"]) + len(oracle.search(there, '"hereonly"')["results"])
    row |= {"median_ms": round(statistics.median(seconds) * 1000), "slowest_ms": round(max(seconds) * 1000),
            "first": sum(r == 1 for r in ranks), "in_first_three": sum(0 < r <= 3 for r in ranks), "of": len(ranks),
            "mrr": round(statistics.mean(1 / r if r else 0 for r in ranks), 2), "leaks": leaks}
    archive.close()
    return row


def main() -> None:
    table = []
    for count in [int(n) for n in sys.argv[1:]] or [100, 1000, 10000]:
        table.append(measure(count))
        print(table[-1], flush=True)
    (HERE / "results" / "archive-size.json").write_text(json.dumps(table, indent=1), encoding="utf-8")
    with psycopg.connect(settings.database_url, autocommit=True) as db:
        db.execute(f"DROP DATABASE {NAME} WITH (FORCE)")


if __name__ == "__main__":
    main()
