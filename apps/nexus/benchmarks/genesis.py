"""Finds universes with the real model, in a scratch database, and times every stage.

uv run python -m benchmarks.genesis [--wishes 2] [--blind 2] [--pages 1] [--name genesis]
"""
import argparse
import contextlib
import time

import psycopg
from psycopg.conninfo import make_conninfo

from benchmarks.probe import Peak, save, unload
from engines.genesis.engine import Genesis
from engines.weaver.engine import Weaver
from services.archive import Archive
from services.llm import ModelProblem, create_model
from services.sanitize import read
from services.settings import Settings

SCRATCH = "elsewhere_bench_genesis"
WISHES = ["a world where it is always the last day of summer", "a quiet country run by librarians after the sea went away",
          "everyone shares one enormous house", "steam-age moon colony obsessed with etiquette",
          "a city where cats hold public office"]
PLACES = ["U-20417", "U-73350", "U-08112", "U-55901", "U-61733"]

if __name__ == "__main__":
    ask = argparse.ArgumentParser()
    ask.add_argument("--wishes", type=int, default=2)
    ask.add_argument("--blind", type=int, default=2)
    ask.add_argument("--pages", type=int, default=1)
    ask.add_argument("--name", default="genesis")
    options = ask.parse_args()
    base = Settings()  # so that it can be pointed at the Ollama elsewhere-start.cmd runs
    with psycopg.connect(base.database_url, autocommit=True) as db:
        db.execute(f"DROP DATABASE IF EXISTS {SCRATCH} WITH (FORCE)")
        db.execute(f"CREATE DATABASE {SCRATCH}")
    archive = Archive(make_conninfo(base.database_url, dbname=SCRATCH))
    archive.open()
    model = create_model(base, archive)
    genesis, weaver = Genesis(archive, model, contextlib.nullcontext), Weaver(archive, model, "content")
    genesis._begin = lambda signal: None  # run here instead, one after another
    unload()
    rows = []
    for wish, place in [*((wish, None) for wish in WISHES[:options.wishes]), *(("", place) for place in PLACES[:options.blind])]:
        signal = genesis.seek(wish, place)
        with archive.pool.connection() as db:
            seen = db.execute("SELECT count(*) AS n FROM model_calls").fetchone()["n"]
        row, started = {"wish": wish or None, "universe": signal["universe_id"]}, time.perf_counter()
        with Peak() as watch:
            try:
                genesis.find(signal)
            except ModelProblem as problem:
                row["lost"] = str(problem)
        row["seconds"] = round(time.perf_counter() - started, 1)
        with archive.pool.connection() as db:
            row["calls"] = [(c["purpose"], c["output_tokens"], c["s"]) for c in db.execute(
                "SELECT purpose, output_tokens, round(seconds::numeric, 1)::float AS s FROM model_calls ORDER BY id OFFSET %s", (seen,))]
        row |= watch.peak
        if "lost" not in row:
            universe = archive.universe(signal["universe_id"])
            row |= {"name": universe["name"], "tagline": universe["tagline"], "year": universe["year"],
                    "genesis": universe["genesis"], "sites": archive.sites(universe["id"]),
                    "facts": [fact["statement"] for fact in archive.founding_facts(universe["id"])], "pages": []}
            for site in row["sites"][:options.pages]:
                started = time.perf_counter()
                page, _ = weaver.visit(universe, site["host"])
                row["pages"].append({"address": site["host"], "seconds": round(time.perf_counter() - started, 1),
                                     "layout": page["site_theme"]["layout"], "text": read(page["html"])[1],
                                     "html": page["html"], "css": page["css"]})
        rows.append(row)
        print({key: value for key, value in row.items() if key not in ("genesis", "facts", "pages", "sites")},
              [(p["address"], p["layout"], p["seconds"]) for p in row.get("pages", [])], flush=True)
        save(options.name, rows)
    archive.close()
