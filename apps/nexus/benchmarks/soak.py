"""Somebody who reads for hours, in a minute or two. Stand-in model, own database.

uv run python -m benchmarks.soak [rounds]        a round is a new page, four known ones, two searches, a letter, and a look at everything

What is looked for is anything that grows with every request, or gets slower.
"""
import json
import statistics
import sys
import time

import psycopg
from fastapi.testclient import TestClient
from psycopg.conninfo import make_conninfo

from api.main import create_app
from benchmarks.oracle import HERE
from services.fake_model import FakeModel
from services.instruments import own_memory
from services.settings import Settings, settings

NAME = "elsewhere_soak"


def main() -> None:
    rounds, result = int(sys.argv[1]) if len(sys.argv) > 1 else 250, []
    with psycopg.connect(settings.database_url, autocommit=True) as db:
        db.execute(f"DROP DATABASE IF EXISTS {NAME} WITH (FORCE)")
        db.execute(f"CREATE DATABASE {NAME}")
    chosen = Settings(_env_file=None, database_url=make_conninfo(settings.database_url, dbname=NAME), backups=HERE.parent / ".vectors" / "none", prefetch_pages=2, prefetch_delay_seconds=0.05)
    at = "/universes/U-00001"
    with TestClient(create_app(chosen, FakeModel()), base_url="http://localhost") as http:
        http.post(f"{at}/visit", json={"address": "dreambank.uni"})
        person = http.post(f"{at}/inhabitants", json={"address": "dreambank.uni"}).json()["id"]
        took: list[float] = []
        for n in range(rounds):
            started = time.perf_counter()
            assert http.post(f"{at}/visit", json={"address": f"place{n}.uni"}).status_code == 200
            for back in range(4):
                assert http.post(f"{at}/visit", json={"address": f"place{n * back // 4}.uni"}).status_code == 200
            http.post(f"{at}/search", json={"query": f"place {n}"})
            http.get(f"{at}/suggestions", params={"typed": f"place{n % 10}"})
            assert '"done"' in http.post(f"{at}/inhabitants/{person}/messages", json={"text": f"Letter {n}."}).text
            for path in ("/universes", "/multiverse", "/journal", f"{at}/history", f"{at}/time", "/alive"):
                assert http.get(path).status_code == 200
            took.append(time.perf_counter() - started)
            if (n + 1) % (rounds // 5) == 0:
                part = took[-(rounds // 5):]
                desk = http.app.state.desk
                result.append({"rounds": n + 1, "requests": (n + 1) * 14, "nexus_mb": own_memory(), "round_ms": round(1000 * statistics.median(part)), "jobs_left": len(desk.jobs)})
                print(result[-1], flush=True)
    (HERE / "results" / "soak.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    with psycopg.connect(settings.database_url, autocommit=True) as db:
        db.execute(f"DROP DATABASE IF EXISTS {NAME} WITH (FORCE)")


if __name__ == "__main__":
    main()
