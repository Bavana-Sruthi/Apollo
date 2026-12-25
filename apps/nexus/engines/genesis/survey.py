"""What to ask the model at each stage, and what to do with an answer that does not hold up.

Every stage has a `check` that repairs what it can and lists what it cannot.
"""
import re

from engines.canon.recall import stems
from engines.genesis.coordinates import dice_for
from models.worlds import LINE, Ground, Order, Past, Wires
from services.address import HOST

SYSTEM = """You survey worlds that already exist, for an atlas. Report what is there as plain, exact fact.
- Dry, specific and human. Strangeness is ordinary to the people who live with it.
- Follow one difference all the way down: into law, money, manners, small annoyances.
- Everyday life matters more than wars or heroes. No prophecies, crystals, chosen ones, dystopias or magic academies.
- Use only the names you are given for people and places, or plain descriptive names for institutions.
- Never mention fiction, stories, AI, or our own world."""


def _list(lines) -> str:
    return "\n".join(f"- {line}" for line in lines)


def bearings(place: dict, wish: str) -> str:
    """What is known before looking: the coordinates, and what the seeker asked for."""
    wanted = (f'A seeker describes the world they are looking for: "{wish}"\nFind the world that fits. '
              "What they said decides everything it touches, whatever the readings below say. "
              "Do not repeat their words: report what follows from them.") if wish else (
              f"The one strange thing reported from there: {place['anomaly']}.")
    readings = [f"The year is {place['year']}.", f"Machines: {place['machines']}.", f"The people are {place['temper']}."]
    if not wish:  # a small model lets these drown out what was asked for
        readings += [f"The land: {place['land']}.", f"It lives on {place['trade']}."]
    return f"{wanted}\n\nReadings:\n{_list(readings)}"


def so_far(found: dict) -> str:
    ground = found["ground"]
    lines = [f"{ground['name']}: {ground['premise']}", *ground["nature"], *ground["society"]]
    if order := found.get("order"):
        lines += [f"{order['office']} {order['ruler']} is in charge. {order['government']}", order["economy"],
                  f"Capital: {order['capital']}. Money: {order['money']} ({order['symbol']}).",
                  *(f"{i['name']}: {i['role']}" for i in order["institutions"])]
    if past := found.get("past"):
        lines += [*(f"{e['year']}: {e['event']}" for e in past["events"]), *(f"{p['name']}: {p['role']}" for p in past["people"])]
    return "Already established:\n" + _list(lines)


# Stages

def ask_ground(place, wish, found):
    return bearings(place, wish) + (f"\n\nPlace names there sound like: {', '.join(place['places'][:4])}."
                                    "\n\nReport what is fundamentally different there: its laws of nature, and the rules people live by.")


def check_ground(answer: dict, place: dict, found: dict, taken: list[str]) -> list[str]:
    problems = []
    answer["name"] = answer["name"].strip(" .\"'")
    if answer["name"].lower() in {name.lower() for name in taken}:
        # Two worlds may share a word, not a name.
        answer["name"] = f"{answer['name']} of {place['places'][0]}"
    if len(answer["name"]) < 3:
        problems.append("It needs a name.")
    seen: list[set] = []
    for key in ("nature", "society"):
        kept = []
        for law in answer[key]:
            words = stems(law)
            if len(words) >= 3 and not any(len(words & old) > 0.75 * len(words | old) for old in seen):
                seen.append(words)
                kept.append(_sentence(law))
        answer[key] = kept
    if not answer["nature"]:
        problems.append("Give at least two different laws of nature.")
    if len(answer["society"]) < 2:
        problems.append("Give at least three different rules people live by.")
    return problems


def ask_order(place, wish, found):
    lead = f'The seeker asked for: "{wish}"\n\n' if wish else f"One reading says it is ruled by {place['government']}.\n\n"
    return (f"{so_far(found)}\n\n{lead}Its people have names like {', '.join(place['people'][:5])}. "
            f"Places: {', '.join(place['places'])}. The year is {place['year']}, and machines there are {place['machines']}."
            "\n\nReport who runs it, what it lives on, its peoples, customs and prices.")


def check_order(answer: dict, place: dict, found: dict, taken: list[str]) -> list[str]:
    answer["institutions"] = _distinct(answer["institutions"])
    answer["peoples"] = _distinct(answer["peoples"])
    answer["prices"] = _distinct(answer["prices"], "thing")
    answer["symbol"] = place["sign"]
    if answer["capital"].lower() == found["ground"]["name"].lower():
        answer["capital"] = place["places"][1]
    answer["money"] = answer["money"].strip(" .").lower()
    if len(answer["ruler"].split()) < 2 or not re.search(r"[A-Za-z]", answer["ruler"]):
        answer["ruler"] = place["people"][0]
    problems = []
    if len(answer["institutions"]) < 2:
        problems.append("Give at least three institutions with different names.")
    if len(answer["prices"]) < 2:
        problems.append("Give prices for three different things.")
    return problems


def ask_past(place, wish, found):
    order, year = found["order"], place["year"]
    return (f"{so_far(found)}\n\nThe year now is {year}. {order['ruler']} is alive and in charge. "
            f"Other people there: {', '.join(place['people'][1:8])}.\n\nReport its history as five or six events between "
            f"{year - 400} and {year}, starting with the one where its history left ours, and four or five people worth knowing. "
            "Most are alive now. At least one is dead and still matters.")


def check_past(answer: dict, place: dict, found: dict, taken: list[str]) -> list[str]:
    year, order = place["year"], found["order"]
    events = {event["year"]: event for event in answer["events"] if 0 < event["year"] <= year}
    history: list[dict] = []
    for y in sorted(events):
        told = _sentence(re.sub(rf"^\W*(In )?{y}\W+", "", events[y]["event"]))
        # Small models like to end by saying again how things are.
        if not any(len(stems(told) & stems(e["event"])) > 0.6 * len(stems(told)) for e in history):
            history.append({"year": y, "event": told})
    answer["events"] = history
    people = _distinct(answer["people"])
    for person in people:
        if not 0 < person["died"] <= year:
            person["died"] = 0
        said = re.search(r"\b(?:died|dead)\b", person["role"], re.I)
        if said and not person["died"]:
            years = [int(y) for y in re.findall(r"\b\d{3,4}\b", person["role"]) if int(y) <= year]
            person["died"] = years[0] if years else year - 1
    ruler = next((p for p in people if p["name"].lower() == order["ruler"].lower()), None)
    if ruler:
        ruler["died"] = 0
    else:
        people.insert(0, {"name": order["ruler"], "role": order["office"], "died": 0})
    answer["people"] = people
    # Nobody does things for longer than a life.
    for person in people:
        until = person["died"] or year
        answer["events"] = [e for e in answer["events"] if person["name"].lower() not in e["event"].lower()
                            or until - LIFETIME <= e["year"] <= until]
    problems = []
    if len(answer["events"]) < 4:
        problems.append(f"Give at least five events in different years, none after {year}. "
                        f"Name living people only in events after {year - LIFETIME}.")
    if len(people) < 3:
        problems.append("Give at least four different people.")
    return problems


def ask_wires(place, wish, found):
    return (f"{so_far(found)}\n\nPeople there reach each other through {place['machines']}, and have built an internet on it. "
            f"They are {place['temper']}.\n\nReport how people write on it, and five sites that belong to this world and no other: "
            "different kinds, different owners, at least one official, one private and one slightly disreputable.")


def check_wires(answer: dict, place: dict, found: dict, taken: list[str]) -> list[str]:
    sites, hosts, names = [], set(), set()
    for site in answer["sites"]:
        word = re.sub(r"[^a-z0-9-]", "", site["host"].lower().split("://")[-1].split(".")[0].replace(" ", "-")).strip("-")
        word = word or re.sub(r"[^a-z0-9]", "", site["name"].lower())
        host = f"{word[:24].strip('-')}.{place['ending']}"
        if HOST.match(host) and host not in hosts and site["name"].lower() not in names:
            hosts.add(host)
            names.add(site["name"].lower())
            sites.append({**site, "host": host})
    answer["sites"] = sites
    return ["Give five sites with different names and addresses."] if len(sites) < 4 else []


STAGES = {
    "ground": (Ground, ask_ground, check_ground),
    "order": (Order, ask_order, check_order),
    "past": (Past, ask_past, check_past),
    "wires": (Wires, ask_wires, check_wires),
}


def _sentence(text: str) -> str:
    """One finished sentence, even if the model ran out of room in the middle of it."""
    text = " ".join(text.split())
    if len(text) >= LINE - 2 and not re.search(r"[.!?…]$", text):
        whole = re.match(r"(.{40,}[.!?])\s", text)
        clause = re.match(r"(.{40,})(?:[,;:—]| (?:and|but|which|that|because|so|leading|ensuring|creating|making) )", text)
        text = whole[1] if whole else clause[1] if clause else text.rpartition(" ")[0]
    return text if re.search(r"[.!?…]$", text) else text.rstrip(",;:- ") + "."


def _distinct(items: list[dict], key: str = "name") -> list[dict]:
    return list({item[key].strip().lower(): item for item in reversed(items) if item[key].strip()}.values())[::-1]


# Turning what was found into a universe

def founding_facts(place: dict, found: dict) -> list[tuple[str, str, str, str]]:
    """(subject, attribute, value, statement), derived rather than asked for, so they always agree."""
    ground, order, past = found["ground"], found["order"], found["past"]
    name, sign = ground["name"], order["symbol"]
    facts = [
        (name, "capital", order["capital"], f"{order['capital']} is the capital of {name}."),
        (name, "government", order["government"], _sentence(order["government"])),
        (name, "economy", order["economy"], _sentence(order["economy"])),
        (name, "money", order["money"], f"Money in {name} is counted in {order['money']}."),
        (order["money"], "sign", sign, f"Prices are written with {sign} before the number, as in {sign}40."),
        (order["ruler"], "office", order["office"], f"{order['ruler']} is {order['office']}."),
        *((p["thing"], "price", f"{sign}{p['amount']}", f"Usual price, {p['thing'].lower()}: {sign}{p['amount']}.")
          for p in order["prices"]),
        *((i["name"], "role", i["role"], f"{i['name']}: {_sentence(i['role'])}") for i in [*order["institutions"], *order["peoples"]]),
        *((f"technology of {name}", str(n), line, _sentence(line)) for n, line in enumerate(order["technology"], 1)),
        *((f"customs of {name}", str(n), line, _sentence(line)) for n, line in enumerate(order["customs"], 1)),
        *((f"events of {event['year']}", "event", event["event"], f"In {event['year']}: {event['event']}") for event in past["events"]),
        *((p["name"], "known as", p["role"], f"{p['name']}: {_sentence(p['role'])}") for p in past["people"]
          if p["name"].lower() != order["ruler"].lower()),
        *((p["name"], "died", str(p["died"]), f"{p['name']} died in {p['died']}.") for p in past["people"] if p["died"]),
    ]
    seen, kept = set(), []
    for fact in facts:
        key = fact[0].lower(), fact[1]
        if key not in seen and fact[2].strip():
            seen.add(key)
            kept.append(fact)
    return kept


def checks_for(place: dict, found: dict) -> dict:
    """What CANON can hold pages to without a model. The same format as universes/canon."""
    order, people = found["order"], found["past"]["people"]
    sign = order["symbol"]
    return {
        "always": [f"Prices are written with {sign} before the number, as in {sign}40.",
                   *(f"Usual price, {p['thing'].lower()}: {sign}{p['amount']}." for p in order["prices"][:2])],
        "aliases": {person["name"]: [person["name"].split()[-1]] for person in people if len(person["name"].split()) > 1},
        "conditions": [{
            "who": person["name"], "since": person["died"],
            "cannot": r"\b(is|says|said|told|writes|works|lives|teaches|runs|still|today|will|tomorrow|next)\b",
            "unless": r"\b(named|portrait|statue|remembered|grave|buried|dead|died|late|memory|museum|if|once)\b",
            "law": f"{person['name']} died in {person['died']}.",
        } for person in people if person["died"]],
        "spelling": [{"write": rf"(\d[\d.,]*)\s?{re.escape(sign)}(?!\s?\d)", "as": sign + r"\1"},
                     {"write": rf"{re.escape(sign)}\s+(\d)", "as": sign + r"\1"}],
    }


def founding_document(place: dict, found: dict, wish: str, looks: dict) -> dict:
    """`genesis` of the new universe, in the shape WEAVER and CANON already read."""
    ground, order, past, wires = (found[stage] for stage in STAGES)
    return {
        "premise": _sentence(ground["premise"]), "laws": [*ground["nature"], *ground["society"]],
        "institutions": order["institutions"], "people": [{"name": p["name"], "role": p["role"]} for p in past["people"]],
        "history": past["events"], "voice": wires["voice"].rpartition(".")[0] + ".",
        "style": f"Built on {place['machines']}. Its people are {place['temper']}.",
        "peoples": order["peoples"], "technology": order["technology"], "customs": order["customs"],
        "government": order["government"], "economy": order["economy"], "land": "" if wish else place["land"],
        "wish": wish, "identity": looks, "checks": checks_for(place, found),
    }


LIFETIME = 75  # longest time between something a person did and their death, or now

INSPECTOR = ("You check statements about a world against its laws. A statement disagrees only if it cannot be true while "
             "the laws hold. Anything the laws do not mention agrees.")


def ask_inspector(laws: list[str], statements: list[str]) -> str:
    numbered = "\n".join(f"{n}. {statement}" for n, statement in enumerate(statements))
    return f"<laws>\n{_list(laws)}\n</laws>\n\n<statements>\n{numbered}\n</statements>"


def readings(found: dict, seed: int) -> list[str]:
    """A few lines to show while the rest is still out of reach. Never the name: that comes last."""
    dice, lines = dice_for(seed, "readings"), []
    if ground := found.get("ground"):
        lines += ground["nature"][:2] + dice.sample(ground["society"], 1)
    if order := found.get("order"):
        lines += dice.sample(order["customs"], 1) + [f"They pay in {order['money']}."]
    if past := found.get("past"):
        lines += [f"{event['year']}. {event['event']}" for event in dice.sample(past["events"][:-1], 1) + past["events"][-1:]]
    if wires := found.get("wires"):
        lines += [f"Something answers at {wires['sites'][0]['host']}."]
    hide = (found.get("ground") or {}).get("name", "")
    return [line.replace(hide, "this place") if len(hide) > 3 else line for line in lines]
