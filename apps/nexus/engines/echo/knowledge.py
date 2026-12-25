"""What somebody knows. Decided once for each fact, kept, and never left to the model.

sure     it is about them, their work, or what everybody there knows
heard    they have come across it, and may have it wrong
unknown  never shown to them, so that they cannot let it slip
"""
import re
from collections.abc import Sequence

from engines.canon.recall import relevant, stems
from engines.loom.theme import chance
from engines.weaver.engine import sentences

# Attributes of founding facts that nobody can live there without knowing.
COMMON = {"capital", "money", "sign", "symbol", "price", "quiet hours", "definition"}
TRADE, EARSHOT = 0.34, 0.24  # how close a fact is to somebody's work, for them to know it or have heard of it
AVOIDED = 0.45  # how close it is to something they are ignorant of
RUMOUR = 0.15  # share of everything else that has reached them anyway
ABOUT = 0.3  # how close a fact is to what is asked, to be what is asked about


def alike(a: Sequence[float] | None, b: Sequence[float] | None) -> float:
    return sum(x * y for x, y in zip(a, b)) if a and b else 0.0


def acquaint(person: dict, site: dict, fact: dict, meaning) -> str:
    """How well somebody knows a fact. The same answer every time."""
    said = fact["statement"].lower()
    own = person["name"].split()[-1].lower() in _words(said)
    if person["keeper"]:
        own = own or fact["site_id"] == site["id"] or site["name"].lower() in said
    if own:
        return "sure"
    vector = meaning.of(fact["statement"])
    if any(alike(meaning.of(topic), vector) >= AVOIDED or stems(topic) and stems(topic) <= stems(said)
           for topic in person["persona"]["ignorant_of"]):
        return "unknown"
    if fact["page_id"] is None and fact["attribute"].lower() in COMMON:
        return "sure"
    work = f"{person['occupation']}. {site['description'] if person['keeper'] else ''}"
    near = alike(meaning.of(work), vector) if vector else 0.4 * bool(relevant([fact["statement"]], work, 1))
    if near >= TRADE:
        return "sure"
    if near >= EARSHOT or chance("rumour", person["name"], fact["statement"]).random() < RUMOUR:
        return "heard"
    return "unknown"


def _words(text: str) -> set[str]:
    return set(re.findall(r"[^\W_]+(?:-[^\W_]+)*", text.replace("'s", "")))


def tidings(person: dict, event: dict, meaning) -> str:
    """Whether an event has reached somebody, and how reliably. The same answer every time."""
    said = event["statement"].lower()
    if person["name"].lower() in said or person["keeper"] and person["site_name"].lower() in said:
        return "sure"
    luck = chance("tidings", person["name"], event["seq"], event["hash"]).random()
    if event["weight"] >= 3:
        return "sure"
    if event["weight"] == 2:
        return "sure" if luck < 0.7 else "heard"
    if alike(meaning.of(f"{person['occupation']}. {person['site_description'] if person['keeper'] else ''}"), meaning.of(event["statement"])) >= TRADE:
        return "sure"
    return "heard" if luck < 0.35 else "unknown"


def recall(facts: list[dict], message: str, self_told: str, meaning, limit: int = 6) -> tuple[list[dict], bool]:
    """The facts somebody can bring to bear on a message, best first, and whether it is about something
    they know nothing of. `facts` includes the unknown ones, which are never returned. `self_told` is what
    they can say of themselves."""
    vectors = [meaning.of(part) for part in _parts(message)]
    scored = []
    by_words = set(relevant([fact["statement"] for fact in facts], message, 4))
    for fact in facts:
        vector = meaning.of(fact["statement"])
        near = max((alike(one, vector) for one in vectors), default=0.0)
        scored.append((near, fact))
    scored.sort(key=lambda pair: -pair[0] - 0.15 * (pair[1]["statement"] in by_words))
    known = [fact for near, fact in scored if fact["how"] != "unknown" and (near >= 0.2 or fact["statement"] in by_words)][:limit]
    unknown = max((near for near, fact in scored if fact["how"] == "unknown"), default=0.0)
    told = max([near for near, fact in scored if fact["how"] != "unknown"]
               + [alike(one, meaning.of(part)) for one in vectors for part in sentences(self_told)], default=0.0)
    return known, unknown >= ABOUT and unknown > told


def _parts(message: str) -> list[str]:
    return [part for part in sentences(message) if len(part) > 8][:8] or [message]
