"""What CHRONOS keeps track of in a universe, and how an event changes it.

Not people: a handful of numbers for the whole place, one for each institution, what things cost, who
holds which post, and who has died. All whole numbers, so that every computer gets the same result.
"""
import hashlib
import json
import re
from dataclasses import dataclass, field
from functools import lru_cache

from engines.canon.recall import STOPWORDS, stems
from engines.canon.rules import checks
from engines.genesis.coordinates import locate

YEAR = 365
LEVELS = ("prosperity", "order", "trust", "learning", "land")  # 0 to 1000, and 500 is ordinary
HEADS = {"governor", "director", "head", "president", "chair", "master", "minister"}


@dataclass(frozen=True)
class Setting:
    """What never changes about a universe, taken from its founding canon."""

    id: str
    seed: int
    name: str
    year: int
    capital: str
    institutions: list[str]
    groups: list[str]
    names: list[str]  # people there, and more that sound like them
    prices: dict[str, dict]  # thing -> value, sign, statement
    posts: dict[str, dict]  # title -> holder, and how canon puts it
    silent: list[str]  # dead or otherwise out of it from the start
    laws: str
    rest: dict = field(repr=False, default_factory=dict)  # the universe itself


def setting(universe: dict, founding: list[dict]) -> Setting:
    """`founding` is every founding fact, those that have since ended as well."""
    world, prices, posts = universe["genesis"], {}, {}
    capital = next((f["value"] for f in founding if f["attribute"].lower() == "capital"), "")
    if not capital:  # the place most facts are about
        places = [f["subject"] for f in founding if f["attribute"].lower() in ("population", "quiet hours")]
        capital = places[0] if places else universe["name"]
    for fact in founding:
        amount = re.fullmatch(r"(\D{1,2})(\d{1,6})", fact["value"])
        if "price" in fact["attribute"].lower() and amount and fact["value"] in fact["statement"]:
            prices[fact["subject"]] = {"value": int(amount[2]), "sign": amount[1], "attribute": fact["attribute"], "statement": fact["statement"]}
        elif fact["attribute"].lower() == "office":
            posts[fact["value"]] = {"holder": fact["subject"], "of": "", "attribute": fact["attribute"]}
        elif fact["attribute"].lower() in HEADS:
            posts[f"{fact['attribute'].capitalize()} of {the(fact['subject'])}"] = {
                "holder": fact["value"], "of": fact["subject"], "attribute": fact["attribute"]}
    cast = [bare(person["name"]) for person in world["people"]]
    more = locate(universe["seed"])["people"]
    given, family = (list(dict.fromkeys(name.split()[at] for name in cast + more if len(name.split()) > 1)) for at in (0, -1))
    return Setting(
        universe["id"], universe["seed"], universe["name"], universe["year"], capital,
        [one["name"] for one in world["institutions"]], [one["name"] for one in world.get("peoples", []) if one["name"] not in cast],
        cast + [f"{a} {b}" for a in given for b in family if f"{a} {b}" not in cast], prices, posts,
        [bare(one["who"]) for one in checks(universe).get("conditions", [])], " ".join(world["laws"]), universe)


def bare(name: str) -> str:
    return re.sub(r"^(?:Dr|Doctor|Governor|Professor|Captain|Judge)\.? ", "", name)


def the(name: str) -> str:
    """Institutions are written about with an article if they are the kind of thing that has one."""
    kinds = r"(council|ministry|bureau|office|reserve|exchange|union|guild|board|authority|registry|society|committee|department|court|" \
            r"archives?|bank|school|service|company|agency|commission|assembly|institute|museum|exchequer|league|network|council)"
    return name if re.match(r"the ", name, re.I) or not re.search(rf"\b{kinds}\b", name, re.I) or name.split()[0].endswith("'s") else f"the {name}"


class Dice:
    """Chance that depends only on the seed and on what is being decided, never on what was decided before."""

    def __init__(self, seed: int):
        self.seed = seed

    def roll(self, sides: int, *about) -> int:
        """0 to sides - 1."""
        text = "|".join(map(str, (self.seed, *about)))
        return int.from_bytes(hashlib.sha256(text.encode()).digest()[:8], "big") % sides

    def between(self, low: int, high: int, *about) -> int:
        return low + self.roll(high - low + 1, *about)

    def pick(self, items: list, *about):
        return items[self.roll(len(items), *about)] if items else None


def begin(place: Setting) -> dict:
    """The state on day 0. JSON, so that it can be saved as it is."""
    dice = Dice(place.seed)
    return {
        "day": 0, "seq": 0, "hash": "", "levels": {level: dice.between(430, 570, "level", level) for level in LEVELS}, "population": 1000,
        "standing": {name: dice.between(420, 620, "standing", name) for name in place.institutions},
        "prices": {thing: price["value"] for thing, price in place.prices.items()},
        "posts": {title: post["holder"] for title, post in place.posts.items()},
        "dead": {}, "rules": {}, "used": {}, "last": {}, "moved": {}, "queue": [],
    }


def apply(state: dict, event: dict) -> None:
    """The one way a state changes. Folding all events over `begin` gives the state again."""
    for effect in event["effects"]:
        match effect:
            case ["level", level, by]:
                state["levels"][level] = max(0, min(1000, state["levels"][level] + by))
                if event["weight"] and abs(by) >= 30:
                    state["moved"][level] = event["seq"]  # what to blame if something comes of it
            case ["people", by]:
                state["population"] = max(100, state["population"] + by)
            case ["standing", name, by]:
                state["standing"][name] = max(0, min(1000, state["standing"][name] + by))
            case ["price", thing, value]:
                state["prices"][thing] = value
            case ["post", title, holder]:
                state["posts"][title] = holder
            case ["dead", name]:
                state["dead"][name] = event["day"]
            case ["rule", item, body]:
                state["rules"][item] = {"by": body, "seq": event["seq"]}
            case ["repeal", item]:
                del state["rules"][item]
            case ["used", item]:
                state["used"][item] = event["day"]
            case ["fact", *_]:
                pass  # for the archive only
            case _:
                raise ValueError(f"unknown effect {effect}")
    state["last"][event["kind"]] = event["day"]
    for name in event["about"]:
        state["last"][f"{event['kind']} {name}"] = event["day"]
    state["day"], state["seq"], state["hash"] = event["day"], event["seq"], event["hash"]


def seal(before: str, event: dict) -> str:
    body = {key: event[key] for key in ("seq", "day", "domain", "kind", "weight", "headline", "statement", "about", "cause", "origin", "effects")}
    return hashlib.sha256((before + json.dumps(body, sort_keys=True, ensure_ascii=False)).encode()).hexdigest()[:32]


def date_of(place_year: int, day: int) -> tuple[int, int]:
    """The year, and the day of it from 1. A universe is found on the first day of a year."""
    return place_year + day // YEAR, day % YEAR + 1


def ago(days: int) -> str:
    if days < 2:
        return "today" if days < 1 else "yesterday"
    if days < 60:
        return f"{days} days ago"
    return f"{days // 30} months ago" if days < 2 * YEAR else f"{days // YEAR} years ago"


def concerns(event: dict, text: str) -> bool:
    """Whether a page is about anything an event was about."""
    low = text.lower()
    return any(name.lower() in low for name in event["about"])


@lru_cache(8192)
def touches(text: str, laws: str) -> bool:
    """Whether something harmless anywhere else might be against the laws here. If a law says anything
    about bells, nothing is made up about bells."""
    ordinary = {"peopl", "one", "new", "day", "first", "made", "mak", "must", "tim", "year", "plac"} | STOPWORDS
    return bool((stems(text) & stems(laws)) - ordinary)
