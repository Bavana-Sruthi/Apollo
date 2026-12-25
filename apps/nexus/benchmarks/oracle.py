"""How well ORACLE finds things, and how fast. No model, own database.

uv run python -m benchmarks.oracle [held]     held: the queries that were not used to adjust anything
"""
import json
import statistics
import sys
from pathlib import Path

import psycopg
from psycopg.conninfo import make_conninfo

from engines.oracle import engine
from engines.oracle.engine import Oracle
from services.archive import Archive
from services.meaning import meaning
from services.settings import settings

HERE, NAME = Path(__file__).parent, "elsewhere_oracle"
WAYS = {
    "words": {"exact": 1, "loose": .5, "wider": 0, "alike": 0},
    "meaning": {"exact": 0, "loose": 0, "wider": 0, "alike": 1},
    "both": {**engine.WEIGHTS, "wider": 0},
    "both, expanded": engine.WEIGHTS,
}


def lines(name: str) -> list[list[str]]:
    return [line.split("|") for line in (HERE / name).read_text(encoding="utf-8").splitlines() if line and line[0] != "#"]


def main() -> None:
    with psycopg.connect(settings.database_url, autocommit=True) as db:
        db.execute(f"DROP DATABASE IF EXISTS {NAME} WITH (FORCE)")
        db.execute(f"CREATE DATABASE {NAME}")
    archive = Archive(make_conninfo(settings.database_url, dbname=NAME))
    archive.open()
    dreams = archive.universe("U-00001")
    for address, site, title, words in lines("oracle_pages.txt"):
        archive.save_page("U-00001", address, site_name=site, site_description=site, title=title, css="", html=f"<p>{words}</p>",
                          model="hand", links={}, claims=[], dropped=[])
    queries = "oracle_queries_held.txt" if "held" in sys.argv else "oracle_queries.txt"
    oracle, table = Oracle(archive, None, meaning()), []
    oracle.search(dreams, "warm up")
    normal = engine.WEIGHTS
    for way, weights in WAYS.items():
        engine.WEIGHTS = weights
        ranks, seconds = [], []
        for query, wanted in lines(queries):
            answer = oracle.search(dreams, query)
            found = [result["address"] for result in answer["results"]]
            ranks.append(found.index(wanted) + 1 if wanted in found else 0)
            seconds.append(answer["seconds"])
            if way == "both, expanded" and ranks[-1] != 1:
                print(f"  {ranks[-1] or 'not found':>9}  {query}: {found[:2]}  also {answer['also']}")
        table.append({"way": way, "first": sum(r == 1 for r in ranks), "in_first_three": sum(0 < r <= 3 for r in ranks),
                      "of": len(ranks), "mrr": round(statistics.mean(1 / r if r else 0 for r in ranks), 2),
                      "ms": round(statistics.median(seconds) * 1000), "slowest_ms": round(max(seconds) * 1000)})
        print(table[-1])
    engine.WEIGHTS = normal
    archive.close()
    (HERE / "results" / ("oracle-held.json" if "held" in sys.argv else "oracle.json")).write_text(json.dumps(table, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
