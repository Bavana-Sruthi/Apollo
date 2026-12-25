"""What writing ahead is worth, measured through the real API with the real model.

uv run python -m benchmarks.prefetch
"""
import time

import psycopg
from fastapi.testclient import TestClient
from psycopg.conninfo import make_conninfo

from api.main import create_app
from benchmarks.probe import save
from services.archive import Archive
from services.settings import Settings

SCRATCH = "elsewhere_bench"

if __name__ == "__main__":
    base = Settings(_env_file=None)
    with psycopg.connect(base.database_url, autocommit=True) as db:
        db.execute(f"DROP DATABASE IF EXISTS {SCRATCH} WITH (FORCE)")
        db.execute(f"CREATE DATABASE {SCRATCH}")
    settings = Settings(_env_file=None, database_url=make_conninfo(base.database_url, dbname=SCRATCH))
    look = Archive(settings.database_url)
    out = {}
    with TestClient(create_app(settings)) as http:
        look.pool.open()

        def drafts() -> list[str]:
            with look.pool.connection() as db:
                return [row["address"] for row in db.execute("SELECT address FROM drafts ORDER BY created_at")]

        def visit(address: str) -> float:
            started = time.perf_counter()
            while (reply := http.post("/universes/U-00001/visit", json={"address": address})).status_code == 202:
                pass
            assert reply.status_code == 200, reply.text
            return round(time.perf_counter() - started, 2)

        out["first page, not prepared"] = visit("dreambank.uni")
        started = time.perf_counter()
        while not drafts() and time.perf_counter() - started < 90:
            time.sleep(0.2)
        ready = drafts()[0]
        out["reading time until the first likely page is ready"] = round(time.perf_counter() - started, 1)
        out["that page, prepared"] = visit(ready)
        while http.app.state.desk.guess is None:
            time.sleep(0.05)
        time.sleep(4)  # well into writing the next guess
        out["was writing ahead when interrupted"] = http.app.state.desk.guess is not None
        out["another page, interrupting that"] = visit("nightmarket.uni/complaints")
    look.pool.close()
    print(out)
    save("prefetch", out)
