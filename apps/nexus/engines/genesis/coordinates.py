"""Where a universe is decides what it is like.

A small model asked for something unique gives everybody the same thing. So everything that
should differ between worlds is settled here, from the seed, and the model only describes it.
"""
import hashlib
from random import Random

THINGS = """shadows|echoes|names|rivers|clocks|mirrors|storms|grief|birthdays|staircases|maps|salt|silence|
lost objects|moths|tides|handwriting|bridges|colours|bells|luck|doors|letters|fog|footprints|lullabies|orchards|
promises|keys|harbours|bees|lamps|rumours|gravity|breath|snow|portraits|recipes|knots|chimneys|horizons|second thoughts""".replace("\n", "").split("|")
CHANGES = [
    "{} can be owned, taxed and inherited", "{} arrive a day before whatever causes them",
    "{} may only be used under licence", "{} remember whoever used them last", "{} are farmed, and the harvest is failing",
    "{} are the only fuel anyone has found", "{} are the only evidence a court will accept",
    "{} are slowly running out, and nobody agrees who took them", "{} always tell the truth, which is awkward",
    "{} can be lent but never given", "{} grow heavier the longer they are kept", "{} belong to the dead, who are consulted",
    "{} migrate every winter and the country moves with them", "{} have been on strike for eleven years",
    "{} work only for people who are not in a hurry", "{} must be returned at the end of a life",
    "there are exactly as many {} as people, and there always have been", "{} were abolished within living memory",
    "{} can be repaired but never made", "{} are contagious",
]
GOVERNMENTS = [
    "a parliament that may only sit during rain", "a monarchy chosen by lottery every nine years", "a guild of retired judges",
    "a republic of islands that vote by lamp", "a regency for a ruler who has never been found", "a board of lighthouse keepers",
    "a confederation of railway towns", "an elected choir", "two rival civil services, both legitimate",
    "a city council that inherited a continent by mistake", "a senate of the oldest person from each village",
    "a ministry that has outlived its state", "a cooperative of river pilots", "a court that rules by precedent alone",
]
MACHINES = [
    "pneumatic tubes and mechanical switchboards", "clockwork, wound by municipal employees", "glass valves and warm radio",
    "tidal engines and copper wire", "looms that calculate", "airships and paper tape", "geothermal steam and brass telephones",
    "trained birds and very good filing", "early mainframes, shared by whole districts", "fibre lines grown rather than laid",
    "magnetic wire recorders and trams", "solar mirrors and semaphore towers", "quiet biotechnology, treated as gardening",
    "satellites nobody remembers launching",
]
LANDS = [
    "an archipelago in a shallow sea", "a high plateau above permanent cloud", "one very long city along a canal",
    "salt flats crossed by causeways", "a ring of towns around a lake with no bottom", "terraced cliffs facing a cold ocean",
    "marshland drained and re-drained for centuries", "a desert that was a seabed, with the ships still in it",
    "forest so old that it has street names", "a peninsula that is slowly rotating", "volcanic hills full of hot springs",
    "a river delta that redraws itself each spring",
]
TRADES = [
    "insurance", "repair", "the export of weather records", "ferries and tolls", "seed banks", "the notary trade",
    "salvage", "bookbinding and paper", "bell founding", "cold storage", "mapmaking", "beekeeping", "apprenticeships, bought and sold",
    "the maintenance of other people's machines",
]
TEMPERS = [
    "courteous, evasive and fond of forms", "blunt, thrifty and secretly sentimental", "proud of being bored",
    "litigious but hospitable", "superstitious about paperwork", "cheerful about disasters, touchy about soup",
    "melancholy, musical and punctual", "suspicious of anyone who arrives early", "modest to the point of rudeness",
    "obsessed with precedence and queues",
]
REAL_ENDINGS = {"com", "org", "net", "edu", "gov", "mil", "int", "info", "app", "dev", "bar", "bet", "bid", "bio", "bot", "cab",
                "cam", "car", "cat", "day", "eco", "eus", "fan", "fit", "fly", "foo", "fox", "fun", "gal", "gay", "hiv", "hot",
                "how", "ink", "kim", "lat", "law", "lol", "man", "map", "med", "men", "moe", "mov", "new", "now", "one", "ong",
                "pet", "pro", "pub", "red", "ren", "rio", "rip", "run", "sew", "sex", "ski", "soy", "tax", "tel", "top", "vet",
                "vin", "vip", "win", "wtf", "xin", "xyz", "zip"}


def seed_of(universe_id: str, wish: str = "") -> int:
    """One seed for each place, so tuning to the same place again means the same coordinates."""
    return int.from_bytes(hashlib.sha256(f"{universe_id}|{wish}".encode()).digest()[:8], "big") >> 1


def dice_for(seed: int, about: str) -> Random:
    return Random(f"{seed} {about}")


def sounds(seed: int) -> dict:
    """A set of sounds of its own, and names made of them."""
    dice = dice_for(seed, "sounds")
    starts = dice.sample("b br d dr f fl g gr h k kl l m n p pr r s sk st t th tr v w y z sh ch hw qu".split(), 11)
    vowels = dice.sample("a e i o u ae ei ia ou oa ee y au".split(), 5)
    ends = dice.sample("l m n r s t nd rn th ck sk ll mm ve st sh d x".split(), 6) + [""] * dice.randrange(2, 7)

    def word(parts: int) -> str:
        return "".join(dice.choice(starts) + dice.choice(vowels) for _ in range(parts - 1)) + (
            dice.choice(starts) + dice.choice(vowels) + dice.choice(ends))

    def names(count: int, parts: tuple) -> list[str]:
        found: list[str] = []
        while len(found) < count:
            name = word(dice.choice(parts)).capitalize()
            if 3 <= len(name) <= 10 and name not in found:
                found.append(name)
        return found

    ending = ""
    while not ending or ending in REAL_ENDINGS or not 3 <= len(ending) <= 5:
        ending = word(1)
    return {"first": names(9, (1, 2, 2)), "last": names(9, (2, 2, 3)), "places": names(6, (2, 2, 3)), "ending": ending}


def locate(seed: int) -> dict:
    """Everything about a universe that does not depend on the model."""
    dice = dice_for(seed, "place")
    thing, change = dice.choice(THINGS), dice.choice(CHANGES)
    names = sounds(seed)
    people = [f"{first} {last}" for first, last in zip(names["first"], names["last"])]
    return {
        "anomaly": change.format(thing), "year": dice.choice((dice.randrange(1740, 2000), dice.randrange(2000, 2600),
                                                              dice.randrange(300, 4800))),
        "government": dice.choice(GOVERNMENTS), "machines": dice.choice(MACHINES), "land": dice.choice(LANDS),
        "trade": dice.choice(TRADES), "temper": dice.choice(TEMPERS), "people": people, "places": names["places"],
        "ending": names["ending"], "stability": round(dice.uniform(0.41, 0.98), 2),
    }
