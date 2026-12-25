"""How well claims are judged, against benchmarks/canon_claims.txt.

uv run python -m benchmarks.canon rules  [dev|test|all]           add `figures` for the claims about amounts and time
uv run python -m benchmarks.canon model  [dev|test|all] [model]   the model judges every claim, seeing every fact
uv run python -m benchmarks.canon hybrid [dev|test|all] [model]   rules first, the model only for what is left
"""
import sys
import time
from pathlib import Path

import yaml

from engines.canon.engine import Canon
from engines.canon.rules import Rules
from engines.loom.theme import chance
from models.drafts import Claim, Verdict
from services.llm import LanguageModel
from services.providers.ollama import Ollama
from services.settings import ROOT, Settings


def world() -> tuple[dict, list[dict]]:
    """The universe as written on disk. No database is needed, let alone the real one."""
    raw = yaml.safe_load((ROOT / "universes/handcrafted/U-00001-dream-economy.yaml").read_text(encoding="utf-8"))
    keys = ("subject", "attribute", "value", "statement")
    facts = [dict(zip(keys, map(str, fact))) for fact in raw.pop("facts")]
    return {"id": raw["id"], "year": raw["year"], "name": raw["name"], "genesis": raw}, facts


def cases(split: str, file: str = "canon_claims.txt") -> list[tuple[bool, Claim]]:
    """(whether it contradicts canon, the claim)"""
    out = []
    for line in Path(__file__).with_name(file).read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            part, label, subject, attribute, value, statement = line.split("|")
            if split in (part, "all"):
                out.append((label == "conflict", Claim(subject=subject, attribute=attribute, value=value, statement=statement)))
    return out


def report(name: str, truth: list[bool], said: list[bool], seconds: float | None = None) -> dict:
    caught = sum(t and s for t, s in zip(truth, said))
    false = sum(s and not t for t, s in zip(truth, said))
    row = {"method": name, "claims": len(truth), "right": sum(t == s for t, s in zip(truth, said)),
           "conflicts_caught": f"{caught}/{sum(truth)}", "wrongly_rejected": f"{false}/{len(truth) - sum(truth)}"}
    if seconds is not None:
        row["seconds"] = round(seconds, 1)
    print(row, flush=True)
    return row


class NoArchive:
    """Benchmarks leave no trace in any database."""

    def record_call(self, *_):
        pass


# How CANON asked before Milestone 01.5, kept here to compare against.
OLD_SYSTEM = """You check pages written for a fictional world against what is already true there.

Report a conflict only when a claim or the page text cannot be true alongside a law or fact \
below. New information is not a conflict. Neither are opinions, rumours, jokes, advertising \
exaggeration, or a character being wrong, as long as the page is not stating it as fact. \
Rounded or approximate figures that agree are not conflicts. If nothing conflicts, return an \
empty list."""


def ask_the_old_way(model, universe, facts, claims) -> set[int]:
    lines = lambda items: "\n".join(f"- {item}" for item in items)  # noqa: E731
    numbered = "\n".join(f"{n}. {c.statement}" for n, c in enumerate(claims))
    prompt = (f"The year is {universe['year']}.\n\n<laws>\n{lines(universe['genesis']['laws'])}\n</laws>\n\n<facts>\n"
              f"{lines(fact['statement'] for fact in facts)}\n</facts>\n\n<claims>\n{numbered}\n</claims>\n\n<page_text>\n"
              f"{' '.join(c.statement for c in claims)}\n</page_text>")
    verdict, _ = model.ask("canon", OLD_SYSTEM, prompt, Verdict)
    return {c.claim for c in verdict.conflicts if c.contradicts}


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    figures = "figures" in sys.argv  # those about amounts and time, in a file of their own
    sys.argv = [word for word in sys.argv if word != "figures"]
    how, split = sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else "dev"
    name = sys.argv[3] if len(sys.argv) > 3 else "qwen3:4b"
    universe, facts = world()
    rules, chosen = Rules(universe, facts), cases(split, "canon_figures.txt" if figures else "canon_claims.txt")
    truth, claims = [conflict for conflict, _ in chosen], [claim for _, claim in chosen]
    found = [rules.judge(claim) for claim in claims]
    if how == "rules":
        kinds = {}
        for conflict, claim, finding in zip(truth, claims, found):
            kinds.setdefault((finding.kind, conflict), []).append(f"{claim.statement}  [{finding.reason}]")
        for (kind, conflict), lines in sorted(kinds.items()):
            print(f"\n{kind}, really {'conflict' if conflict else 'ok'}: {len(lines)}")
            if kind == "unsure" or (kind == "conflict") != conflict:
                print("  " + "\n  ".join(lines))
        return report("rules", truth, [finding.kind == "conflict" for finding in found])

    settings = Settings(_env_file=None, weaver_model=name, canon_model=name)
    model = LanguageModel(Ollama(settings), NoArchive(), 2, 0)
    canon = Canon(NoArchive(), model)
    said = [finding.kind == "conflict" for finding in found] if how == "hybrid" else [False] * len(claims)
    # Shuffled the same way every time, so that no batch is all conflicts.
    left = [n for n, finding in enumerate(found) if how == "model" or finding.kind == "unsure"]
    chance("benchmark").shuffle(left)
    model.ask("canon", "Reply.", "Return an empty list.", Verdict)  # so that loading is not timed
    started = time.perf_counter()
    for at in range(0, len(left), 4):
        batch = left[at:at + 4]
        asked = [claims[n] for n in batch]
        wrong = canon.ask(universe, facts, asked) if how == "hybrid" else ask_the_old_way(model, universe, facts, asked)
        for place, n in enumerate(batch):
            said[n] = place in wrong
            if said[n] != truth[n]:
                print("  wrong about:", claims[n].statement, flush=True)
    print("  asked the model about", len(left))
    report(f"{how}, {name}, {split}", truth, said, time.perf_counter() - started)


if __name__ == "__main__":
    main()
