"""Runs a universe forward. Pure: the same setting, state and inputs always give the same events, whether
ten years are asked for at once or a day at a time, and nothing is read or written on the way.

What is due waits in a priority queue. The next thing in each field of life is put there when the last one
has happened, and so is whatever may follow from an event, with the event as its cause."""
import heapq
from collections.abc import Callable, Iterator

from engines.chronos.kinds import CHANCES, KINDS, KINDS_LATER, REST, Draft, Moment, chances, quarter
from engines.chronos.world import Dice, Setting, apply, begin, seal

QUARTER = 91
SOON, LATE = 20, 125  # days between two things in the same field of life that nothing led up to
TRIES = 4
# If several things are due on one day, accounts come first and new developments last.
ORDER = {"quarter": 0, "follow": 1, "arrive": 2}


EDITION = 2  # of what can happen. New universes begin with this one, and each stays with its own


def start(place: Setting, edition: int = 1) -> dict:
    """Day 0, with the first things already on their way."""
    state, dice = begin(place), Dice(place.seed)
    queue = [[QUARTER, ORDER["quarter"], "quarter/1", "quarter", None, {}]]
    for domain in CHANCES:
        queue.append([dice.between(3, LATE, domain, "first"), ORDER["arrive"], f"{domain}/1", "arrive", None, {}])
    heapq.heapify(queue)
    state["queue"] = queue
    if edition > 1:
        state["edition"] = edition
    return state


def run(place: Setting, state: dict, until: int, inputs: list[dict] = (), allowed: Callable[[dict, dict], bool] = lambda *_: True) -> Iterator[dict]:
    """Yields every event up to and including day `until`, changing `state` as it goes. `inputs` are
    events that were imagined, which come after everything else on their day. `allowed` has the last word."""
    dice, queue, waiting = Dice(place.seed), state["queue"], sorted(inputs, key=lambda event: event["seq"])
    while True:
        due = queue[0][0]
        if waiting and waiting[0]["day"] < due and waiting[0]["day"] <= until:
            yield _happen(state, waiting.pop(0))
            continue
        if due > until:
            break
        day, _, path, what, cause, data = heapq.heappop(queue)
        moment = Moment(place, state, day, dice, path, cause, data)
        if what == "quarter":
            yield _happen(state, _event(state, day, "quarter", "ledger", quarter(moment), None))
            heapq.heappush(queue, [day + QUARTER, ORDER["quarter"], _next(path), "quarter", None, {}])
        elif what == "arrive":
            domain = path.partition("/")[0]
            heapq.heappush(queue, [day + dice.between(SOON, LATE, path, "next"), ORDER["arrive"], _next(path), "arrive", None, {}])
            for attempt in range(TRIES):
                moment.path = f"{path}/{attempt}"
                kind = _choose(moment, domain)
                if event := _attempt(moment, kind, allowed):
                    yield _come_about(state, queue, moment, event)
                    break
        elif event := _attempt(moment, what, allowed):
            yield _come_about(state, queue, moment, event)
    state["day"] = max(state["day"], until)


def _next(path: str) -> str:
    name, _, number = path.rpartition("/")
    return f"{name}/{int(number) + 1}"


def _choose(moment: Moment, domain: str) -> str:
    weights = [(kind.__name__, weigh(moment.state["levels"])) for kind, weigh in chances(moment.state)[domain].items()]
    at = moment.roll(sum(weight for _, weight in weights), "kind")
    for name, weight in weights:
        if at < weight:
            return name
        at -= weight
    raise AssertionError("unreachable")


def _attempt(moment: Moment, kind: str, allowed: Callable[[dict, dict], bool]) -> tuple[dict, Draft] | None:
    domain, make = KINDS.get(kind) or KINDS_LATER[kind]
    draft = make(moment)
    if not draft:
        return None
    last, day = moment.state["last"], moment.day
    if any(day - last.get(f"{kind} {name}", -10**6) < REST.get(kind, 30) for name in draft.about):
        return None  # that was only just in the news
    event = _event(moment.state, day, kind, domain, draft, _cause(moment, kind))
    return (event, draft) if sound(moment.place, moment.state, event) and allowed(moment.state, event) else None


def _cause(moment: Moment, kind: str) -> int | None:
    """What led to it: the event that put it in the queue, or else whatever last moved what it depends on."""
    if moment.cause:
        return moment.cause
    level, low = {"shortage": ("land", True), "dearer": ("prosperity", True), "cheaper": ("prosperity", False), "good_year": ("prosperity", False),
                  "unpaid": ("prosperity", True), "inquiry": ("trust", True), "departure": ("order", True), "holiday": ("trust", False)}.get(kind, (None, None))
    if level and (moment.state["levels"][level] < 430 if low else moment.state["levels"][level] > 570):
        return moment.state["moved"].get(level)
    return None


def _event(state: dict, day: int, kind: str, domain: str, draft: Draft, cause: int | None, origin: str = "seed") -> dict:
    event = {"seq": state["seq"] + 1, "day": day, "domain": domain, "kind": kind, "weight": draft.weight, "headline": draft.headline,
             "statement": draft.statement, "about": draft.about, "cause": cause, "origin": origin, "effects": draft.effects}
    return {**event, "hash": seal(state["hash"], event)}


def _come_about(state: dict, queue: list, moment: Moment, made: tuple[dict, Draft]) -> dict:
    event, draft = made
    for n, (kind, low, high, chance, data) in enumerate(draft.follows):
        if moment.roll(100, f"follow {n}") < chance:
            path = f"{moment.path}>{n}"
            heapq.heappush(queue, [event["day"] + moment.between(low, high, f"delay {n}"), ORDER["follow"], path, kind, event["seq"], data])
    return _happen(state, event)


def _happen(state: dict, event: dict) -> dict:
    apply(state, event)
    return event


def sound(place: Setting, state: dict, event: dict) -> bool:
    """What must hold of any event, wherever it comes from. The same is asked of what a model imagines."""
    if event["day"] < state["day"] or event["cause"] and not 0 < event["cause"] < event["seq"]:
        return False
    gone = {*state["dead"], *place.silent}
    for effect in event["effects"]:
        match effect:
            case ["post", title, None]:
                if not state["posts"].get(title):
                    return False
            case ["post", title, holder]:
                if state["posts"].get(title) or holder in gone or holder in state["posts"].values():
                    return False
            case ["dead", name]:
                if name in gone:
                    return False
            case ["price", thing, value]:
                if thing not in state["prices"] or value < 1 or value == state["prices"][thing]:
                    return False
            case ["rule", item, _]:
                if item in state["rules"]:
                    return False
            case ["repeal", item]:
                if item not in state["rules"]:
                    return False
            case ["standing", name, _]:
                if name not in state["standing"]:
                    return False
            case ["level", level, by]:
                if level not in state["levels"] or not isinstance(by, int) or abs(by) > 400:
                    return False
    return True


def replay(place: Setting, events: list[dict]) -> dict:
    """The state, from the saved events alone. Raises ValueError if any of them was changed."""
    state = begin(place)
    for event in events:
        if event["seq"] != state["seq"] + 1 or event["hash"] != seal(state["hash"], event):
            raise ValueError(f"event {event['seq']} is not the one that happened")
        apply(state, event)
    return state
