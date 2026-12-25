"""How reliably ORACLE finds sites nobody has come across. Real model, own database.

uv run python -m benchmarks.discovery
"""
import json
import statistics
import time

import psycopg
from psycopg.conninfo import make_conninfo

from benchmarks.oracle import HERE
from engines.oracle.engine import Oracle
from models.finds import Finds
from services.archive import Archive
from services.llm import ModelProblem, create_model
from services.meaning import meaning
from services.settings import settings

NAME = "elsewhere_discovery"
QUERIES = ["lost umbrellas", "wedding music", "how to repair a kettle", "night school", "cheap boots"]


def main() -> None:
    with psycopg.connect(settings.database_url, autocommit=True) as db:
        db.execute(f"DROP DATABASE IF EXISTS {NAME} WITH (FORCE)")
        db.execute(f"CREATE DATABASE {NAME}")
    archive = Archive(make_conninfo(settings.database_url, dbname=NAME))
    archive.open()
    found = json.loads((HERE / "results" / "genesis.json").read_text(encoding="utf-8"))
    row = next(row for row in found if row["universe"] == "U-79494")
    archive.add_universe({"id": row["universe"], "name": row["name"], "tagline": "", "year": row["year"], "seed": 7, "stability": .5,
                          "entry_address": "records.tall", "genesis": {**row["genesis"], "checks": {}}},
                         [{"host": "records.tall", "name": "The Records", "description": "Everything on file.", "style_notes": "office."}],
                         [], "benchmark")
    model, table = create_model(settings, archive), []
    oracle, ask = Oracle(archive, model, meaning()), model.ask
    said = []

    def listen(purpose, system, prompt, shape):
        answer = ask(purpose, system, prompt, shape)
        if shape is Finds:
            said.append(answer[0])
        return answer

    model.ask = listen
    for universe in ("U-00001", "U-79494"):
        for query in QUERIES:
            before, started, problem = {site["host"] for site in archive.sites(universe)}, time.monotonic(), ""
            said.clear()
            try:
                oracle.reach(archive.universe(universe), query)
            except ModelProblem as error:
                problem = str(error)
            new = {site["host"] for site in archive.sites(universe)} - before
            with archive.pool.connection() as db:
                kept = db.execute("SELECT count(*) n FROM findings WHERE universe_id = %s AND reached AND created_at > now() - make_interval(secs => %s)",
                                  (universe, time.monotonic() - started)).fetchone()["n"]
            table.append({"universe": universe, "query": query, "seconds": round(time.monotonic() - started, 1),
                          "reported": sum(len(answer.pages) for answer in said), "kept": kept, "new_sites": len(new), "problem": problem})
            print(table[-1], flush=True)
            if not kept:
                print("   ", [(page.host, page.path, page.title, page.excerpt) for answer in said for page in answer.pages])
    print({"found_something": sum(bool(row["kept"]) for row in table), "of": len(table), "kept": sum(row["kept"] for row in table),
           "reported": sum(row["reported"] for row in table), "median_s": statistics.median(row["seconds"] for row in table)})
    (HERE / "results" / "discovery.json").write_text(json.dumps(table, indent=1), encoding="utf-8")
    archive.close()
    with psycopg.connect(settings.database_url, autocommit=True) as db:
        db.execute(f"DROP DATABASE {NAME} WITH (FORCE)")


if __name__ == "__main__":
    main()
