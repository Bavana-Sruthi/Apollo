"""CANON: decides which of a page's claims may become part of the world."""
import re
from dataclasses import dataclass, field

from models.drafts import Claim, PageDraft, Verdict
from services.archive import Archive
from services.llm import Model

PAST_EVENTS = {"founded", "established", "created", "opened", "born", "died", "built", "closed"}

SYSTEM = """You check pages written for a fictional world against what is already true there.

Report a conflict only when a claim or the page text cannot be true alongside a law or fact \
below. New information is not a conflict. Neither are opinions, rumours, jokes, advertising \
exaggeration, or a character being wrong, as long as the page is not stating it as fact. \
Rounded or approximate figures that agree are not conflicts. If nothing conflicts, return an \
empty list."""


@dataclass
class Ruling:
    accepted: list[Claim] = field(default_factory=list)
    rejected: list[dict] = field(default_factory=list)  # {"claim": statement or None, "reason": str}


def _plain(value: str) -> str:
    return " ".join(re.sub(r"[^\w\s.]", " ", value.lower()).split())


def _numbers(value: str) -> list[str]:
    return re.findall(r"\d+(?:\.\d+)?", value.replace(",", ""))


class Canon:
    def __init__(self, archive: Archive, model: Model):
        self.archive = archive
        self.model = model

    def review(self, universe: dict, facts: list[dict], draft: PageDraft, text: str) -> Ruling:
        ruling = Ruling()
        known = self.archive.facts_with_keys(universe["id"], draft.claims)
        open_claims: list[Claim] = []
        for claim in draft.claims:
            fact = known.get((claim.subject.lower(), claim.attribute.lower()))
            reason = self.broken_rule(claim, fact, universe["year"])
            if reason:
                ruling.rejected.append({"claim": claim.statement, "reason": reason})
            elif not (fact and _plain(fact["value"]) == _plain(claim.value)):
                open_claims.append(claim)

        # Same-key facts may not be among the retrieved ones, so add them.
        statements = dict.fromkeys(f["statement"] for f in [*facts, *known.values()])
        verdict, _ = self.model.ask("canon", SYSTEM, self._prompt(universe, statements, open_claims, text), Verdict)
        at_fault = {}
        for conflict in verdict.conflicts:
            if not conflict.contradicts:
                continue
            if 0 <= conflict.claim < len(open_claims):
                at_fault[conflict.claim] = conflict.reason
            else:
                ruling.rejected.append({"claim": None, "reason": conflict.reason})
        for number, claim in enumerate(open_claims):
            if number in at_fault:
                ruling.rejected.append({"claim": claim.statement, "reason": at_fault[number]})
            else:
                ruling.accepted.append(claim)
        return ruling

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
    def _prompt(universe: dict, statements, claims: list[Claim], text: str) -> str:
        laws = "\n".join(f"- {law}" for law in universe["genesis"]["laws"])
        facts = "\n".join(f"- {statement}" for statement in statements)
        numbered = "\n".join(f"{n}. {c.statement}" for n, c in enumerate(claims)) or "(none)"
        return (f"The year is {universe['year']}.\n\n<laws>\n{laws}\n</laws>\n\n<facts>\n{facts}\n</facts>\n\n"
                f"<claims>\n{numbered}\n</claims>\n\n<page_text>\n{text}\n</page_text>")
