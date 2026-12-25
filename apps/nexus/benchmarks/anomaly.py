"""What lies between universes: how fast it is worked out, whether it always holds, and what the model adds.

uv run python -m benchmarks.anomaly logic [count]    graphs, mysteries and their proofs. No model, no database
uv run python -m benchmarks.anomaly archive [count]  a multiverse of so many universes, in a database of its own
uv run python -m benchmarks.anomaly model            what the model says about artifacts. Real model
uv run python -m benchmarks.anomaly people NAME      puts six universes into an empty database of that name, for the browser test
"""
import collections
import copy
import json
import statistics
import sys
import time

import psycopg
from psycopg.conninfo import make_conninfo

from benchmarks.oracle import HERE
from engines.anomaly import graph, mystery, puzzles
from engines.anomaly.engine import Anomaly, objection
from engines.chronos.world import Dice
from engines.genesis.coordinates import locate
from models.dressing import Dressing
from services.archive import Archive
from services.llm import create_model
from services.meaning import meaning
from services.settings import settings

NAME, SEED = "elsewhere_multiverse", 11
SITES = (("records", "office."), ("gazette", "news."), ("market", "market."), ("forum", "forum."), ("museum", "venue."))


def found() -> list[dict]:
    """Universes that GENESIS once found with the real model."""
    return [row for row in json.loads((HERE / "results" / "genesis.json").read_text(encoding="utf-8")) if "genesis" in row]


def scratch(archive: Archive, count: int) -> list[str]:
    """That many universes, each with the laws of one that was found and people of its own."""
    rows, out = found(), []
    for n in range(count):
        genesis, place = copy.deepcopy(rows[n % len(rows)]["genesis"]), f"U-{n + 2:05}"
        for person, name in zip(genesis["people"], locate(7000 + n)["people"]):
            person["name"] = name
        archive.add_universe({"id": place, "name": f"{rows[n % len(rows)]['name']} {n + 2}", "tagline": "", "year": rows[n % len(rows)]["year"], "seed": 7000 + n,
                              "stability": .5, "entry_address": f"records.w{n}x", "genesis": genesis},
                             [{"host": f"{word}.w{n}x", "name": f"The {word}", "description": f"The {word}.", "style_notes": kind} for word, kind in SITES],
                             [(p["name"], "known as", p["role"], f"{p['name']}: {p['role']}.") for p in genesis["people"]], "benchmark")
        out.append(place)
    return out


def ms(act, times: int = 1) -> dict:
    """Milliseconds in the middle, at the 95th percentile and at worst."""
    took = []
    for _ in range(times):
        started = time.perf_counter()
        act()
        took.append(1000 * (time.perf_counter() - started))
    return spread(took)


def spread(took: list[float]) -> dict:
    took = sorted(took)
    return {"median_ms": round(statistics.median(took), 2), "p95_ms": round(took[int(.95 * (len(took) - 1))], 2), "worst_ms": round(took[-1], 2), "of": len(took)}


def save(name: str, result: dict) -> None:
    print(json.dumps(result, indent=1))
    (HERE / "results" / f"anomaly-{name}.json").write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")


def logic(count: int) -> None:
    result: dict = {"graph": {}, "mysteries": {}}
    for size in (100, 1000, 10000, 100000):
        nodes = [{"id": f"U-{n:06}", "seed": n * 7919, "thin": graph.thin(n * 7919, 3)} for n in range(size)]
        if size <= 1000:  # as they really join. Each looks at all before it, so larger ones are made in a simpler way
            edges = [pair for n, node in enumerate(nodes) for pair in graph.touches(node, nodes[:n], 3)]
        else:
            dice = Dice(3)
            edges = [graph.edge(nodes[n]["id"], nodes[dice.roll(n, "to", n, k)]["id"]) for n in range(1, size) for k in range(1 + (n % 3 == 0))]
        around, few = graph.neighbours(edges), 5 if size > 10000 else 30
        ends = [(sorted(around)[Dice(1).roll(len(around), "from", n)], sorted(around)[Dice(1).roll(len(around), "to", n)]) for n in range(few)]
        ways, turn = [graph.route(around, *pair) for pair in ends], iter(ends)
        result["graph"][size] = {"edges": len(edges), "parts": len(graph.clusters(around)), "longest_way": max(map(len, filter(None, ways))) - 1,
                                 "join": ms(lambda: graph.touches(nodes[-1], nodes[:-1], 3), 5), "neighbours": ms(lambda: graph.neighbours(edges), 3),
                                 "route": ms(lambda: graph.route(around, *next(turn)), few), "clusters": ms(lambda: graph.clusters(around), 3)}
    faces = []
    for n, row in enumerate(found() * 6):
        g = row["genesis"]
        faces.append({"id": f"U-{n + 2:05}", "seed": n, "people": locate(7000 + n)["people"][:5], "sites": [f"{word}.w{n}x" for word, _ in SITES],
                      "institutions": [one["name"] for one in g["institutions"]], "laws": " ".join(g["laws"])})
    faces = [face for face in faces if mystery.eligible(face)]
    made, making, proving, walking, failed = [], [], [], [], 0
    for number in range(1, count + 1):
        some = puzzles.shuffled(Dice(number), faces, "some")[:2 + number % 2]
        started = time.perf_counter()
        one = mystery.compose(5, number, some, lambda _: False, shapes=mystery.SHAPES)
        making.append(1000 * (time.perf_counter() - started))
        if not one:
            failed += 1
            continue
        by_id = {face["id"]: face for face in some}
        started = time.perf_counter()
        assert mystery.flaws(one, by_id) == []
        proving.append(1000 * (time.perf_counter() - started))
        started = time.perf_counter()
        kept, drawn = mystery.explore(one)
        walking.append(1000 * (time.perf_counter() - started))
        assert len(kept) == len(one["clues"]) and drawn == 3 and mystery.compose(5, number, some, lambda _: False, shapes=mystery.SHAPES) == one
        made.append(one)
    clues = [clue for one in made for clue in one["clues"]]
    result["mysteries"] = {
        "asked_for": count, "solvable_and_the_same_twice": len(made), "none_possible": failed, "making": spread(making), "whole_proof": spread(proving),
        "walk_only": spread(walking), "clues_each": [min(len(one["clues"]) for one in made), round(len(clues) / len(made), 1), max(len(one["clues"]) for one in made)],
        "channels": {channel: sum(clue["channel"] == channel for clue in clues) for channel in sorted(set(mystery.CHANNELS))},
        "shapes": dict(collections.Counter("-".join([one["stages"][0]["kind"], one["stages"][1]["kind"], "tried" if any(c["constraint"][0] == "tried" for c in one["clues"]) else "figures"]) for one in made)),
        "different_artifacts": len({one["thing"] for one in made}), "different_places": len({one["hidden"] for one in made})}
    save("logic", result)


def new_archive() -> Archive:
    with psycopg.connect(settings.database_url, autocommit=True) as db:
        db.execute(f"DROP DATABASE IF EXISTS {NAME} WITH (FORCE)")
        db.execute(f"CREATE DATABASE {NAME}")
    archive = Archive(make_conninfo(settings.database_url, dbname=NAME))
    archive.open()
    return archive


class Forbidden:
    def ask(self, *_):
        raise AssertionError("no mystery may need the model")


def archive(count: int) -> None:
    store = new_archive()
    try:
        ids, engine = scratch(store, count), Anomaly(store, Forbidden(), meaning(), SEED)
        joining = []
        for place in ids:
            universe, started = store.universe(place), time.perf_counter()
            engine.join(universe)
            joining.append(1000 * (time.perf_counter() - started))
        between = engine.between
        bytes_ = between.rows("""SELECT sum(pg_total_relation_size(c)) AS n FROM unnest(ARRAY['nodes', 'mysteries', 'connections', 'clues', 'conclusions']::regclass[]) c""")[0]["n"]
        # A visitor who has found everything there is, the hidden places aside: the largest journal and atlas possible.
        reach = ms(between.within_reach, 5)
        plain, one = store.universe(ids[0]), between.rows("SELECT universe_id AS u, host FROM clues WHERE channel = 'page' ORDER BY mystery LIMIT 1")[0]
        there = store.universe(one["u"])
        reading = {"page_without_anything": ms(lambda: engine.lay_over(plain, "nowhere.xyz", "<p>x</p>"), 50), "page_with_a_site": ms(lambda: engine.lay_over(there, one["host"], "<p>x</p>"), 50),
                   "search": ms(lambda: engine.strays(there["id"], "an old key"), 50), "atlas_before": ms(engine.atlas, 5)}
        keeping, numbers = [], [row["number"] for row in between.rows("SELECT number FROM mysteries ORDER BY number")]
        for number in numbers[:40]:
            made = between.mystery(number)["structure"]
            for stage in range(3):
                for clue in [clue for clue in made["clues"] if clue["stage"] == stage]:
                    at, started = store.universe(clue["universe"]), time.perf_counter()
                    assert engine.keep(at, number, clue["n"])
                    keeping.append(1000 * (time.perf_counter() - started))
                if stage < 2:
                    assert engine.conclude(number, made["stages"][stage]["answer"]) == "holds"
        after = {"journal_of_40": ms(engine.journal, 3), "atlas": ms(engine.atlas, 5), "route": ms(lambda: engine.route(ids[1], ids[-1]), 5)}
        started = time.perf_counter()
        proof = engine.verify()
        took = round(time.perf_counter() - started, 1)
        assert proof["same_connections"] and proof["same_mysteries"] and not proof["flaws"], proof
        assert "U-00001" not in json.dumps([row["structure"] for row in between.mysteries()])
        save(f"archive-{count}", {"universes": count, "touching": len(between.touching()), "mysteries": len(numbers), "on_disk_mb": round(float(bytes_) / 1e6, 1),
                                  "join": spread(joining), "join_last_50": spread(joining[-50:]), "within_reach": reach, **reading, "keep": spread(keeping), **after,
                                  "everything_worked_out_again_s": took, "proof": {key: proof[key] for key in ("same_connections", "same_mysteries", "flaws")}, "model_calls": 0})
    finally:
        store.close()
        with psycopg.connect(settings.database_url, autocommit=True) as db:
            db.execute(f"DROP DATABASE IF EXISTS {NAME} WITH (FORCE)")


def model() -> None:
    store, log = new_archive(), []
    try:
        ask, stages = create_model(settings, store), [{"kind": "whose", "options": [], "traits": [mystery.HABITS, mystery.MARKS]}]
        from engines.anomaly.engine import SYSTEM
        for thing in ("key", "teacup", "photograph", "hinge", "lens", "whistle"):
            for attempt in range(3):
                started = time.perf_counter()
                told, _ = ask.ask("anomaly", SYSTEM, f"The object: {mystery.OBJECTS[thing]}.\n\nWrite what the journal says about it.", Dressing)
                why = objection(told, {"stages": stages})
                log.append({"thing": thing, "attempt": attempt + 1, "seconds": round(time.perf_counter() - started, 1), "refused": why, **told.model_dump()})
                print(log[-1], flush=True)
                if not why:
                    break
        used = [row for row in log if not row["refused"]]
        save("model", {"artifacts": 6, "told": len(used), "answers": len(log), "median_s": statistics.median(row["seconds"] for row in log), "log": log})
    finally:
        store.close()
        with psycopg.connect(settings.database_url, autocommit=True) as db:
            db.execute(f"DROP DATABASE IF EXISTS {NAME} WITH (FORCE)")


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["logic", *count]:
            logic(int(count[0]) if count else 150)
        case ["archive", *count]:
            archive(int(count[0]) if count else 1000)
        case ["model"]:
            model()
        case ["people", name]:
            store = Archive(make_conninfo(settings.database_url, dbname=name))
            store.open()
            print(*scratch(store, 6))
            store.close()
        case _:
            raise SystemExit(__doc__)
