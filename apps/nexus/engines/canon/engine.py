"""CANON: decides which of a page's claims may become part of the world.

Rules settle what they can for free. A model is asked only about claims that touch
canon in a way the rules cannot judge, and is shown only the facts that bear on them.
"""
import re
from dataclasses import dataclass, field

from engines.canon.recall import relevant
from engines.canon.rules import Rules
from models.drafts import Claim, Verdict
from services.archive import Archive
from services.llm import Model

PAST_EVENTS = {"founded", "established", "created", "opened", "born", "died", "built", "closed"}

SYSTEM = """You check claims about a fictional world against what is already true there.

Report a conflict only when a claim cannot be true alongside a law or fact below. New \
information is not a conflict. Neither is anything the facts do not mention. If nothing \
conflicts, return an empty list."""


@dataclass
class Ruling:
    accepted: list[Claim] = field(default_factory=list)
    # {"claim": statement or None, "reason": str}, and "sentence" if it is about the page's text
    rejected: list[dict] = field(default_factory=list)


def _plain(value: str) -> str:
    return " ".join(re.sub(r"[^\w\s.]", " ", value.lower()).split())


def _numbers(value: str) -> list[str]:
    return re.findall(r"\d+(?:\.\d+)?", value.replace(",", ""))


class Canon:
    def __init__(self, archive: Archive, model: Model):
        self.archive = archive
        self.model = model

    def review(self, universe: dict, facts: list[dict], claims: list[Claim], text: list[str]) -> Ruling:
        """`text` is the page's sentences."""
        ruling = Ruling()
        known = self.archive.facts_with_keys(universe["id"], claims)
        facts = list({f["statement"]: f for f in [*facts, *known.values()]}.values())
        rules = Rules(universe, facts)
        unsure: list[Claim] = []
        for claim in claims:
            fact = known.get((claim.subject.lower(), claim.attribute.lower()))
            reason = self.broken_rule(claim, fact, universe["year"])
            if reason:
                ruling.rejected.append({"claim": claim.statement, "reason": reason})
            elif not (fact and _plain(fact["value"]) == _plain(claim.value)):
                found = rules.judge(claim)
                if found.kind == "conflict":
                    ruling.rejected.append({"claim": claim.statement, "reason": found.reason})
                elif found.kind == "clear":
                    ruling.accepted.append(claim)
                elif found.kind == "unsure":
                    unsure.append(claim)
        for sentence in text:
            if reason := rules.contradicted(sentence):
                ruling.rejected.append({"claim": None, "reason": reason, "sentence": sentence})
        if unsure:
            at_fault = self.ask(universe, facts, unsure)
            for number, claim in enumerate(unsure):
                if number in at_fault:
                    ruling.rejected.append({"claim": claim.statement, "reason": at_fault[number]})
                else:
                    ruling.accepted.append(claim)
        return ruling

    def ask(self, universe: dict, facts: list[dict], claims: list[Claim]) -> dict[int, str]:
        """The model's opinion: number of each claim at fault, and why."""
        verdict, _ = self.model.ask("canon", SYSTEM, self._prompt(universe, facts, claims), Verdict)
        return {c.claim: c.reason for c in verdict.conflicts if c.contradicts and 0 <= c.claim < len(claims)}

    @staticmethod
    def broken_rule(claim: Claim, fact: dict | None, year: int) -> str | None:
        """Contradictions that need no judgement. Differences in wording are left to the model."""
        numbers = _numbers(claim.value)
        if fact and numbers and _numbers(fact["value"]) and numbers != _numbers(fact["value"]):
            return f"Canon already says: {fact['statement']}"
        if claim.attribute.lower() in PAST_EVENTS and re.fullmatch(r"\d{4}", claim.value.strip()):
            if int(claim.value) > year:
                return f"It is {year}, so this has not happened yet."
        return None

    @staticmethod
    def _prompt(universe: dict, facts: list[dict], claims: list[Claim]) -> str:
        everything = [*universe["genesis"]["laws"], *(fact["statement"] for fact in facts)]
        shown = dict.fromkeys(s for claim in claims for s in relevant(everything, f"{claim.subject} {claim.statement}", 4))
        numbered = "\n".join(f"{n}. {c.statement}" for n, c in enumerate(claims))
        return (f"The year is {universe['year']}.\n\n<facts>\n" + "\n".join(f"- {s}" for s in shown)
                + f"\n</facts>\n\n<claims>\n{numbered}\n</claims>")
