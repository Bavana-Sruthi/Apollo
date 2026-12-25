"""How well GENESIS notices what cannot be true in a world.

uv run python -m benchmarks.inspection diagnose                    each statement, three looks each way, on the dev worlds
uv run python -m benchmarks.inspection score dev|test [run]        the inspection as GENESIS runs it
uv run python -m benchmarks.inspection before dev|test [run]       as it was at first: out only if doubted twice in a row

`run` is any number. Another number shuffles the statements differently.
"""
import json
import sys
import time
from pathlib import Path

from benchmarks.canon import NoArchive
from engines.genesis import survey
from engines.genesis.engine import Genesis
from models.worlds import Breaches, Inspection
from services.llm import LanguageModel
from services.providers.ollama import Ollama
from services.settings import Settings

HERE = Path(__file__).parent


def worlds(split: str) -> list[tuple[str, dict, list[tuple[bool, str, str]]]]:
    """(id, laws, [(contradicts, kind, statement)])"""
    laws = {row["universe"]: row["genesis"]["laws"] for row in json.loads(
        (HERE / "results" / "genesis.json").read_text(encoding="utf-8")) if "genesis" in row}
    found: dict[str, list] = {}
    for line in (HERE / "inspection_claims.txt").read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            world, label, kind, statement = line.split("|")
            found.setdefault(world, []).append((label == "conflict", kind, statement))
    order = list(found)
    chosen = {"dev": order[:5], "test": order[5:], "all": order}[split]
    return [(world, laws[world], found[world]) for world in chosen]


def report(name: str, results: list[tuple[bool, str, bool]], seconds: float, count: int) -> dict:
    share = lambda kind: (sum(said for _, k, said in results if k == kind), sum(k == kind for _, k, _ in results))  # noqa: E731
    row = {"method": name, **{kind: "%d/%d" % share(kind) for kind in ("direct", "implied", "near", "free")},
           "caught": sum(said for truth, _, said in results if truth), "of": sum(truth for truth, _, _ in results),
           "wrongly_rejected": sum(said for truth, _, said in results if not truth), "seconds_per_world": round(seconds / count, 1)}
    print(row, flush=True)
    return row


def twice_in_a_row(genesis: Genesis, laws: list[str], facts: list[tuple], seed: int) -> list[tuple]:
    doubted = list(facts)
    for look in range(2):
        doubted = genesis._disagreeing(laws, doubted, seed + look, Inspection)
    return doubted if len(doubted) < len(facts) else []


def main() -> None:
    model = LanguageModel(Ollama(Settings()), NoArchive(), 2, 0)
    genesis = Genesis(None, model, None)
    how, split, run = (sys.argv[1:] + ["dev", "0"][len(sys.argv) - 2:])[:3]
    genesis._disagreeing(["Rain is wet."], [("", "", "", "Rain is dry.")], 0, Inspection)  # so that loading is not timed
    if how == "diagnose":
        for world, laws, items in worlds("dev"):
            facts = [("", "", "", statement) for _, _, statement in items]
            counts = {statement: [0, 0] for _, _, statement in items}
            for way, shape in enumerate((Inspection, Breaches)):
                for look in range(3):
                    for fact in genesis._disagreeing(laws, facts, look, shape):
                        counts[fact[3]][way] += 1
            for truth, kind, statement in items:
                print(f"{counts[statement][0]}/3 {counts[statement][1]}/3 {'conflict' if truth else 'ok      '} {kind:8}{statement[:100]}", flush=True)
        return
    results, started, chosen = [], time.perf_counter(), worlds(split)
    for world, laws, items in chosen:
        facts, seed = [("", "", "", statement) for _, _, statement in items], int(world[2:]) + 100000 * int(run)
        doubted = {fact[3] for fact in (genesis.doubt(laws, facts, seed) if how == "score" else twice_in_a_row(genesis, laws, facts, seed))}
        results += [(truth, kind, statement in doubted) for truth, kind, statement in items]
        for truth, kind, statement in items:
            if truth != (statement in doubted):
                print(f"  {'missed' if truth else 'wronged'} {kind:8}{statement}", flush=True)
    report(f"{how} {split} {run}", results, time.perf_counter() - started, len(chosen))


if __name__ == "__main__":
    main()
