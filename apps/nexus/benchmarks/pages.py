"""Writes the same pages with a given model, in a scratch database, and times every step.

uv run python -m benchmarks.pages qwen3:4b [--layers 99] [--context 4096] [--name run]
"""
import argparse
import time

import psycopg
from psycopg.conninfo import make_conninfo

from benchmarks.probe import Peak, save, unload
from engines.weaver.engine import Weaver
from services.archive import Archive
from services.llm import ModelProblem, create_model
from services.sanitize import read
from services.settings import Settings

SCRATCH = "elsewhere_bench"
ADDRESSES = ["dreambank.uni", "nightmarket.uni", "dreambank.uni/overdrafts", "insomnia.club", "dreamwatch.uni",
             "sleepedia.uni/great-insomnia", "quietferry.uni", "ministry-of-sleep.uni/licences"]

if __name__ == "__main__":
    ask = argparse.ArgumentParser()
    ask.add_argument("model")
    ask.add_argument("--layers", type=int, default=99)
    ask.add_argument("--context", type=int, default=4096)
    ask.add_argument("--name")
    ask.add_argument("--pages", type=int, default=len(ADDRESSES))
    options = ask.parse_args()

    settings = Settings(_env_file=None, weaver_model=options.model, canon_model=options.model,
                        ollama_gpu_layers=options.layers, ollama_num_ctx=options.context, ollama_timeout_seconds=600)
    with psycopg.connect(settings.database_url, autocommit=True) as db:
        db.execute(f"DROP DATABASE IF EXISTS {SCRATCH} WITH (FORCE)")
        db.execute(f"CREATE DATABASE {SCRATCH}")
    archive = Archive(make_conninfo(settings.database_url, dbname=SCRATCH))
    archive.open()
    weaver = Weaver(archive, create_model(settings, archive), "content")
    universe = archive.universe("U-00001")
    unload()
    rows = []
    for address in ADDRESSES[:options.pages]:
        with archive.pool.connection() as db:
            seen = db.execute("SELECT count(*) AS n FROM model_calls").fetchone()["n"]
        started = time.perf_counter()
        row = {"address": address}
        with Peak() as watch:
            try:
                page, _ = weaver.visit(universe, address)
            except ModelProblem as problem:
                page, row["error"] = None, str(problem)
        row["seconds"] = round(time.perf_counter() - started, 1)
        with archive.pool.connection() as db:
            calls = db.execute("""SELECT purpose, input_tokens, output_tokens, round(seconds::numeric, 1)::float AS seconds
                                  FROM model_calls ORDER BY id OFFSET %s""", (seen,)).fetchall()
            event = db.execute("""SELECT payload FROM events WHERE type = 'page.discovered'
                                  ORDER BY id DESC LIMIT 1""").fetchone()
        row |= {"calls": calls, **watch.peak}
        if page:
            links, text = read(page["html"])
            sites = {link.partition("/")[0] for link in links} - {address.partition("/")[0]}
            row |= {"layout": page["site_theme"]["layout"], "title": page["title"], "words": len(text.split()),
                    "links": len(links), "other_sites": len(sites), "dropped": event["payload"]["dropped_claims"],
                    "facts": [fact["statement"] for fact in archive.facts_from(page["id"])], "text": text}
        rows.append(row)
        print({key: value for key, value in row.items() if key != "text"}, flush=True)
        save(options.name or "pages-" + options.model.partition(":")[0], rows)
    archive.close()
