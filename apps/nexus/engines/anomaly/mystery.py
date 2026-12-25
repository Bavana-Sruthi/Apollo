"""Makes mysteries that can be solved, and proves it.

First the truth is settled: who is the same person in two realities, which hands an artifact went through,
and the five figures of a reality that does not answer. Then as few constraints as leave only that truth.
Then where each is found, so that one leads to the next. The words come last and are put together
from the constraints. `flaws` then walks the whole way like somebody who knows only what they have
found, and a mystery with a single flaw is thrown away.
"""
import re
from collections.abc import Callable

from engines.anomaly import puzzles
from engines.anomaly.graph import in_order
from engines.canon.recall import stems
from engines.chronos.world import Dice, the, touches

OBJECTS = {"key": "a key that fits nothing", "thimble": "a thimble that is always warm", "compass": "a compass that points at whoever holds it",
           "teacup": "a teacup that is never quite empty", "photograph": "a photograph of an empty chair", "button": "a button nobody has lost",
           "ledger": "a ledger with tomorrow's date in it", "whistle": "a whistle that dogs ignore", "spoon": "a spoon with somebody else's initials",
           "envelope": "an envelope that is heavier than its letter", "coin": "a coin with one side", "candle": "a candle that has never been lit and is half gone",
           "pebble": "a pebble that leaves wet marks", "ribbon": "a ribbon the length of a street", "hinge": "a hinge without a door",
           "lens": "a lens that shows the room a minute ago", "needle": "a needle that turns towards the sea", "dice": "a pair of dice that agree"}
HABITS = ["writes in green", "is always early", "drinks tea cold", "keeps their gloves on", "walks close to the wall", "eats standing up", "never finishes a sentence",
          "counts the stairs", "carries two umbrellas", "sits nearest the door", "reads the last page first", "folds every receipt"]
MARKS = ["hums a tune nobody taught them", "wakes at the same minute every night", "signs with a crooked line under the name", "casts a shadow that is a little late",
         "answers to a name they were never given", "knows a street that is not there", "remembers a sister they never had", "dreams in somebody else's handwriting",
         "leaves two sets of footprints", "has a scar from nothing they can recall", "greets people they have not met"]
# How a mystery is put together: who somebody is, who has the object now, and where it leads. The first of each is how they
# all were at first, and is what `compose` makes if it is not told otherwise.
WHO, HOLDS, LEADS = ("whose", "testimony"), ("order", "table"), ("figures", "tried")
SHAPES = tuple((who, holds, leads) for who in WHO for holds in HOLDS for leads in LEADS)
CHANNELS = ("page", "page", "letter", "search", "signal")
HIDDEN = 5  # figures


def eligible(face: dict) -> bool:
    """Whether a universe has enough to hang a mystery on."""
    return len(face["people"]) >= 3 and len(face["sites"]) >= 3 and len(face["institutions"]) >= 2


def compose(multiverse: int, number: int, worlds: list[dict], taken: Callable[[str], bool],
            fits: Callable[[str, str], bool] = lambda *_: True, shapes: tuple = SHAPES[:1]) -> dict | None:
    """A mystery between two or three universes that touch, or None if these will not carry one. `worlds` are
    faces: what is known of a universe from outside. `taken` says whether a coordinate is spoken for,
    `fits` whether something can be said of somebody in a universe without contradicting its canon. `shapes` are
    the ways it may be put together, of which chance takes one."""
    dice = Dice(multiverse)
    for attempt in range(6):
        path = f"mystery/{number}/{attempt}"
        shape = shapes[0] if len(shapes) == 1 else dice.pick(list(shapes), path, "shape")
        made = _compose(dice, path, number, worlds, taken, fits, shape)
        if made and not flaws(made, {world["id"]: world for world in worlds}):
            return made
    return None


def _compose(dice: Dice, path: str, number: int, worlds: list[dict], taken, fits, shape: tuple[str, str, str]) -> dict | None:
    if len(worlds) < 2 or not all(map(eligible, worlds)):
        return None
    first, second = worlds[0], worlds[1]
    laws = " ".join(world["laws"] for world in worlds)
    thing = next((one for one in puzzles.shuffled(dice, sorted(OBJECTS), path, "object") if not touches(OBJECTS[one], laws)), None)
    hidden = next((place for n in range(60) if not taken(place := f"U-{dice.between(2, 99999, path, 'hidden', n):05}")), None)
    if not thing or not hidden:
        return None

    # Who is it
    people = puzzles.shuffled(dice, second["people"], path, "people")[:4]
    known = dice.pick(sorted(first["people"]), path, "known")

    def sayable(pool: list[str], what: str) -> list[str]:
        return [one for one in puzzles.shuffled(dice, pool, path, what) if not touches(one, laws)
                and all(fits(second["id"], f"{who} {one}.") for who in people) and fits(first["id"], f"{known} {one}.")]

    count = len(people)
    traits = (sayable(HABITS, "habits")[:count], sayable(MARKS, "marks")[:count])
    if min(map(len, traits)) < count or known in people:
        return None
    case = tuple(tuple(puzzles.shuffled(dice, range(count), path, what)) for what in ("habit of", "mark of"))
    mark = dice.roll(count, path, "mark")
    whose = puzzles.settle(dice, f"{path}/whose", lambda: puzzles.everybody(count), case, "whose", lambda one: one[1].index(mark), 2, 4,
                           avoid=lambda one: one == ["has", case[1].index(mark), 1, mark])
    if shape[0] == "testimony":  # one of them lies, and which of them is it
        case = dice.roll(count, path, "liar"), dice.roll(count, path, "double")
        mark = case[1]
        whose = puzzles.settle(dice, f"{path}/testimony", lambda: puzzles.testimonies(count), case, "testimony", lambda one: one[1], 3, 5,
                               avoid=lambda one: max(one[1:]) >= count or not fits(second["id"], puzzles.say(one, {"people": people})))
    # Where has it been
    holders = [{"name": the(name), "universe": world["id"]} for world in worlds for name in puzzles.shuffled(dice, world["institutions"], path, "who", world["id"])[:2]]
    holders = puzzles.shuffled(dice, holders, path, "holders")[:4]
    row = tuple(puzzles.shuffled(dice, range(len(holders)), path, "row"))
    last = len(holders) - 1
    if shape[1] == "order":
        order, holder = puzzles.settle(dice, f"{path}/order", lambda: puzzles.orders(len(holders)), row, "order", lambda one: one.index(last), 2, 4), row.index(last)
        gave = None
    else:  # they sit at a round table, and it has gone straight across
        if len(holders) != 4:
            return None
        seats, gave = tuple((seat - row[0]) % 4 for seat in row), dice.roll(4, path, "gave")
        holder = puzzles.across(seats, gave)
        order = puzzles.settle(dice, f"{path}/table", lambda: puzzles.tables(4), seats, "table", lambda one: puzzles.across(one, gave), 2, 4,
                               avoid=lambda one: one[0] == "across" and holder in one[1:])
    # Where is it now
    digits = tuple(int(figure) for figure in hidden[2:])
    if shape[2] == "figures":
        figures = puzzles.settle(dice, f"{path}/figures", lambda: None, digits, "figures", lambda one: one, 4, 6)
    else:
        figures = puzzles.settle(dice, f"{path}/tried", lambda: None, digits, "figures", lambda one: one, 3, 6, alike=5,
                                 pool=[*puzzles.attempts(dice, f"{path}/attempt", digits), ["sum", sum(digits)]])
    if not whose or not order or not figures:
        return None

    named = [f"{_upper(one['name'])}, {one['universe']}" for one in holders]
    stages = [
        {"kind": "whose", "options": people, "answer": people[case[1].index(mark)], "traits": [list(traits[0]), list(traits[1])], "known": known,
         "mark": mark, "at": [first["id"], second["id"]]} if shape[0] == "whose" else
        {"kind": "testimony", "options": people, "answer": people[mark], "known": known, "at": [first["id"], second["id"]]},
        {"kind": "order", "options": named, "answer": named[holder], "at": sorted({one["universe"] for one in holders})} if shape[1] == "order" else
        {"kind": "table", "options": named, "answer": named[holder], "gave": gave, "at": sorted({one["universe"] for one in holders})},
        {"kind": "figures", "answer": hidden, "at": [world["id"] for world in worlds]},
    ]
    names = {"people": people, "traits": traits, "things": named}
    # The first is where the known one lives, the second where the other does, the third where the artifact went last.
    begins = (first, second, next(world for world in worlds if world["id"] == holders[holder]["universe"]))
    clues: list[dict] = []
    for stage, constraints in enumerate((whose, order, figures)):
        clues += _place(dice, f"{path}/{stage}", stage, constraints, names, worlds, begins[stage], thing, len(clues))
    clues[0]["said"] = (f"{known}, {first['id']}, is somebody in {second['id']} as well. It has to do with {OBJECTS[thing]}. {clues[0]['said']}" if shape[0] == "testimony" else
                        f"{known}, {first['id']}, {traits[1][mark]}. So does somebody in {second['id']}, and it is the same person. "
                        f"It has to do with {OBJECTS[thing]}. {clues[0]['said']}")
    return {"number": number, "worlds": [world["id"] for world in worlds], "thing": thing, "artifact": OBJECTS[thing], "hidden": hidden,
            "stages": stages, "clues": _pointed(clues, thing)}


def _place(dice: Dice, path: str, stage: int, constraints: list, names: dict, worlds: list[dict], begins: dict, thing: str, start: int) -> list[dict]:
    """Where each constraint is found. The first is in the universe `begins`, and leads to two others, and those to two more."""
    out = []
    for n, constraint in enumerate(constraints):
        world = worlds[dice.roll(len(worlds), path, "world", n)] if n else begins
        channel = "signal" if n == 0 and stage == 0 else dice.pick(list(CHANNELS), path, "channel", n)
        used = {(one["universe"], one["host"]) for one in out}
        hosts = [host for host in puzzles.shuffled(dice, sorted(world["sites"]), path, "host", n) if (world["id"], host) not in used]
        out.append({"n": start + n, "stage": stage, "constraint": constraint, "said": puzzles.say(constraint, names), "channel": channel, "universe": world["id"],
                    "host": (hosts or sorted(world["sites"]))[0] if channel in ("page", "letter") else None, "keyword": thing if channel in ("letter", "search") else None,
                    "needs": [start + (n - 1) // 2] if n else [], "after": stage})  # `after`: how many conclusions come first
    return out


def _pointed(clues: list[dict], thing: str) -> list[dict]:
    """Ends each clue with where the ones after it are."""
    for clue in clues:
        clue["leads"] = [pointer(other) for other in clues if clue["n"] in other["needs"]]
    return clues


def pointer(clue: dict) -> str:
    """Tells somebody how to find a clue. Everything they need to know is in it."""
    where, host = clue["universe"], clue["host"]
    match clue["channel"]:
        case "page":
            return f"Look at {host}, {where}."
        case "letter":
            return f"Write to whoever answers at {host}, {where}, and mention the {clue['keyword']}."
        case "search":
            return f"Search for the {clue['keyword']} in {where}."
        case "signal":
            return f"Listen to {where}."
    raise ValueError(clue["channel"])


def told(clue: dict) -> str:
    return " ".join([clue["said"], *clue["leads"]])


def _upper(text: str) -> str:
    return text[0].upper() + text[1:]


# Proof

def concluded(stage: dict, constraints: list) -> set:
    """What could still be the answer of a stage, for somebody who has found these constraints."""
    if stage["kind"] == "whose":
        return {stage["options"][who] for who in puzzles.answers(puzzles.everybody(len(stage["options"])), constraints, lambda one: one[1].index(stage["mark"]))}
    if stage["kind"] == "testimony":
        return {stage["options"][who] for who in puzzles.answers(puzzles.testimonies(len(stage["options"])), constraints, lambda one: one[1])}
    if stage["kind"] == "table":
        return {stage["options"][who] for who in puzzles.answers(puzzles.tables(len(stage["options"])), constraints, lambda one: puzzles.across(one, stage["gave"]))}
    if stage["kind"] == "order":
        last = len(stage["options"]) - 1
        return {stage["options"][who] for who in puzzles.answers(puzzles.orders(len(stage["options"])), constraints, lambda one: one.index(last))}
    return {"U-" + "".join(map(str, one)) for one in puzzles.left(None, constraints)}


def explore(mystery: dict) -> tuple[list[int], int]:
    """Goes the whole way knowing only what has been found: a clue can be found once something already in
    hand says where it is, and a conclusion drawn once only one is left. Returns the clues in the order they
    were found, and how many conclusions could be drawn."""
    stages, clues, found, drawn = mystery["stages"], mystery["clues"], [], 0
    read = " ".join(opening(mystery, 0))
    while True:
        news = [clue for clue in clues if clue["n"] not in found and clue["after"] <= drawn and all(n in found for n in clue["needs"])
                and pointer(clue) in read and (not clue["keyword"] or re.search(rf"\b{clue['keyword']}\b", read))]
        if news:
            for clue in news:
                found.append(clue["n"])
                read += " " + told(clue)
            continue
        if drawn == len(stages):
            return found, drawn
        left = concluded(stages[drawn], [clue["constraint"] for clue in clues if clue["n"] in found and clue["stage"] == drawn])
        if left != {stages[drawn]["answer"]}:
            return found, drawn
        drawn += 1
        read += " " + " ".join(opening(mystery, drawn))


def opening(mystery: dict, drawn: int) -> list[str]:
    """What there is to go on once so many conclusions have been drawn: where the next stage begins."""
    return [pointer(clue) for clue in mystery["clues"] if clue["stage"] == drawn and not clue["needs"]]


def flaws(mystery: dict, faces: dict[str, dict]) -> list[str]:
    """Everything wrong with a mystery. Only one with nothing wrong is ever let into the world."""
    stages, clues, wrong = mystery["stages"], mystery["clues"], []
    if [clue["n"] for clue in clues] != list(range(len(clues))):
        return ["clues are not numbered"]
    if in_order({clue["n"]: clue["needs"] for clue in clues}) is None:
        return ["clues wait for each other"]
    for clue in clues:
        face, n = faces.get(clue["universe"]), clue["n"]
        if not face or clue["universe"] not in mystery["worlds"]:
            wrong.append(f"clue {n} is in no universe of this mystery")
            continue
        if clue["channel"] not in CHANNELS or (clue["channel"] in ("page", "letter")) != bool(clue["host"]) or clue["host"] and clue["host"] not in face["sites"]:
            wrong.append(f"clue {n} is nowhere")
        if any(clues[other]["stage"] != clue["stage"] for other in clue["needs"]) or clue["after"] != clue["stage"]:
            wrong.append(f"clue {n} is out of turn")
        if puzzles.say(clue["constraint"], _names(mystery)) not in clue["said"]:
            wrong.append(f"clue {n} does not say what it means")
    for number, stage in enumerate(stages):
        constraints = [clue["constraint"] for clue in clues if clue["stage"] == number]
        if concluded(stage, constraints) != {stage["answer"]}:
            wrong.append(f"stage {number} does not have one answer")
        elif any(concluded(stage, [one for one in constraints if one is not without]) == {stage["answer"]} for without in constraints if without[0] != "sum"):
            wrong.append(f"stage {number} says more than it needs to")
    if not re.fullmatch(r"U-\d{5}", mystery["hidden"]) or stages[-1]["answer"] != mystery["hidden"] or mystery["hidden"] in " ".join(map(told, clues)):
        wrong.append("the hidden place is not hidden")
    if not stems(mystery["thing"]) or mystery["thing"] not in mystery["artifact"]:
        wrong.append("nobody could ask about the artifact")
    if not wrong:
        found, drawn = explore(mystery)
        if len(found) != len(clues) or drawn != len(stages):
            wrong.append(f"somebody would get stuck after clue {found[-1] if found else 'none'}")
    return wrong


def _names(mystery: dict) -> dict:
    whose, order = mystery["stages"][0], mystery["stages"][1]
    return {"people": whose["options"], "traits": whose.get("traits", [[], []]), "things": order["options"]}
