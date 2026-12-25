"""CHRONOS: time in every universe.

A universe has a clock of its own. Nothing runs while nobody is there: when somebody comes back, the days
since are simulated in one go, without the model, and saved together. What has happened is never
changed. The model is asked for one thing only, and only when a visitor is reading the chronicle: a development
that no table of possibilities would have come up with. It has to pass the same checks and is then
an input to the simulation, as fixed as the seed.
"""
import logging
import re
from datetime import datetime, timezone

from engines.canon.inspection import doubt
from engines.canon.recall import stems
from engines.canon.rules import Rules, checks
from engines.chronos import simulate
from engines.chronos.kinds import Draft
from engines.chronos.world import YEAR, Dice, Setting, apply, bare, concerns, date_of, setting, the
from models.developments import Development
from services.archive import Archive
from services.llm import Model
from services.sanitize import read

log = logging.getLogger("uvicorn.error")

USUAL = 24  # world days in a real day
AT_MOST = 10 * YEAR  # days simulated at once. After a longer absence, this much has passed.
BETWEEN = 45  # days between two developments imagined by the model
NOTICED = 1  # least weight of what a visitor is shown

SYSTEM = """You keep the chronicle of a world that already exists. Report one development that nobody expected.
- Ordinary life: work, law, manners, small inventions, a dispute. No wars, prophecies, heroes or magic.
- It follows from how things are there, and obeys the laws.
- Dry and exact. One thing only, already finished, with one concrete detail.
- Not about who holds an office, who died, or what something costs: that is recorded elsewhere.
- Never mention fiction, AI, or our own world."""


class Chronos:
    def __init__(self, archive: Archive, model: Model, pace: float = 24, clock=lambda: datetime.now(timezone.utc), edition: int = 1):
        """`edition` is what can happen in universes that begin from now on."""
        self.archive, self.model, self.pace, self.clock, self.edition = archive, model, pace, clock, edition
        self._settings: dict[str, Setting] = {}

    # The present

    def now(self, universe: dict) -> dict:
        """The universe as it is today, after whatever has happened since anybody last looked. A universe
        without a clock is returned as it is. The stored one is never changed."""
        clock = self.archive.clock(universe["id"])
        if not clock:
            return universe
        if self._due(clock)[0] > clock["day"]:
            self.catch_up(universe)
            clock = self.archive.clock(universe["id"])
        return present(universe, self.setting(universe), clock["state"], clock["day"])

    def setting(self, universe: dict) -> Setting:
        """Worked out once, as nothing about how a universe began ever changes."""
        if universe["id"] not in self._settings:
            if len(self._settings) > 50:
                self._settings.clear()
            self._settings[universe["id"]] = setting(universe, self.archive.first_facts(universe["id"]))
        return self._settings[universe["id"]]

    def _due(self, clock: dict) -> tuple[int, float]:
        """The day it should be, and the same with the hours."""
        passed = max(0.0, (self.clock() - clock["anchor_at"]).total_seconds()) / 86400 * clock["pace"] if clock["running"] else 0.0
        exact = max(clock["anchor_day"] + passed, clock["day"])
        return min(int(exact), clock["day"] + AT_MOST), exact

    def catch_up(self, universe: dict) -> list[dict]:
        """Simulates up to today. All of it is saved or none of it, and two visitors cannot do it twice."""
        with self.archive.time(universe["id"]) as time:
            clock = time.clock
            until, exact = self._due(clock)
            if until <= clock["day"]:
                return []
            place, state = self.setting(universe), clock["state"]
            prices = dict(state["prices"])  # as they were, which `changes` brings up to date as it goes
            events = list(simulate.run(place, state, until, allowed=Lawful(universe)))
            time.happen(events, [change for event in events for change in changes(place, prices, event)])
            # After a very long absence the rest of it is let go, or it would have to be lived through later.
            time.save(state, until, self.clock() if exact > until + 1 else None)
        log.info("%s: %d days, %d events", universe["id"], until - clock["day"], len(events))
        return events

    # The clock

    def begin(self, universe: dict, running: bool = True) -> None:
        """Gives a universe a clock, if it has none."""
        self.archive.add_clock(universe["id"], simulate.start(self.setting(universe), self.edition), running and self.pace > 0, self.pace, self.clock())

    def set(self, universe: dict, running: bool | None = None, pace: float | None = None, skip: int = 0) -> None:
        """Pauses, resumes, changes how fast time passes, or lets some of it pass at once."""
        if not self.archive.clock(universe["id"]):
            self.begin(universe, running=False)
        self.catch_up(universe)
        with self.archive.time(universe["id"]) as time:
            _, exact = self._due(time.clock)
            pace = time.clock["pace"] if pace is None else pace
            # New universes may be set to stand still, but one that is told to run has to get somewhere.
            time.wind(exact + skip, self.clock(), time.clock["running"] if running is None else running, pace or (USUAL if running else 0))
        if skip:
            self.catch_up(universe)

    def time(self, universe: dict, arrive: bool = False) -> dict:
        """What the clock says, and what was missed since the last visit. `arrive` ends the absence."""
        clock = self.archive.clock(universe["id"])
        if not clock:
            return {"year": universe["year"], "day": 1, "running": False, "pace": self.pace, "passed": 0, "away": None}
        now = self.now(universe)
        clock = self.archive.clock(universe["id"])
        year, day = date_of(universe["year"], clock["day"])
        missed = clock["day"] - clock["seen_day"]
        away = None
        if missed > 0:
            news = [event for event in self.archive.happenings(now["id"], after_day=clock["seen_day"], least=2, limit=200)]
            news = sorted(sorted(news, key=lambda event: (-event["weight"], -event["day"]))[:4], key=lambda event: event["seq"])
            away = {"days": missed, "events": [self._shown(universe, event) for event in news]} if news else None
        if arrive and missed > 0:
            self.archive.seen(universe["id"], clock["day"])
        return {"year": year, "day": day, "running": clock["running"], "pace": clock["pace"], "passed": clock["day"], "away": away}

    def since(self, universe: dict, page: dict) -> dict:
        """How old a page is, and what has happened since that it does not know about."""
        if "now" not in universe or universe["now"]["day"] <= page["day"]:
            return {"age": 0, "since": []}
        text = f"{page['site_name']} {read(page['html'])[1]}"
        news = [event for event in self.archive.happenings(universe["id"], after_day=page["day"], newest=True, limit=150) if concerns(event, text)]
        return {"age": universe["now"]["day"] - page["day"], "since": [event["statement"] for event in news[:4]][::-1]}

    # The past

    def _shown(self, universe: dict, event: dict) -> dict:
        year, day = date_of(universe["year"], event["day"])
        return {**{key: event[key] for key in ("seq", "domain", "weight", "headline", "statement", "cause", "origin")}, "year": year, "day": day}

    def chronicle(self, universe: dict, before: int | None = None, domain: str | None = None, limit: int = 40) -> dict:
        """Newest first, each with what led to it and what came of it."""
        events = self.archive.happenings(universe["id"], before=before, domain=domain, least=NOTICED, limit=limit + 1, newest=True)
        shown = events[:limit]
        near = self.archive.happenings_by_seq(universe["id"], [event["cause"] for event in shown if event["cause"]])
        after = self.archive.consequences(universe["id"], [event["seq"] for event in shown])
        return {"more": len(events) > limit, "events": [
            {**self._shown(universe, event),
             "because": near[event["cause"]]["headline"] if event["cause"] in near else None,
             "led_to": [{"seq": one["seq"], "headline": one["headline"]} for one in after if one["cause"] == event["seq"]]} for event in shown]}

    def verify(self, universe: dict) -> dict:
        """Works the present out again in both ways: from what was saved, and from the seed."""
        place, events = self.setting(universe), self.archive.happenings(universe["id"], least=0, limit=None)
        clock = self.archive.clock(universe["id"])
        told, saved = simulate.replay(place, events), clock["state"]
        parts = [key for key in told if key not in ("queue", "day")]
        state = simulate.start(place, saved.get("edition", 1))
        again = list(simulate.run(place, state, clock["day"], [event for event in events if event["origin"] == "model"], Lawful(universe)))
        return {"events": len(events), "from_events": all(told[key] == saved[key] for key in parts),
                "from_seed": [event["hash"] for event in again] == [event["hash"] for event in events] and state["queue"] == saved["queue"]}

    # What nobody would have thought of

    def may_imagine(self, universe: dict) -> bool:
        clock = self.archive.clock(universe["id"])
        return bool(clock) and clock["day"] - clock["state"]["last"].get("development", -BETWEEN) >= BETWEEN and clock["day"] > 0

    def imagine(self, universe: dict) -> dict | None:
        """One development by the model, checked and kept, or None if none held up. `universe` is the present."""
        if not self.may_imagine(universe):
            return None
        recent = self.archive.happenings(universe["id"], least=NOTICED, limit=8, newest=True)[::-1]
        recent = [event for event in recent if event["kind"] not in ("dearer", "cheaper")]  # or it is about nothing else
        problem, topic = "", self._topic(universe)
        for _ in range(3):
            thing, _model = self.model.ask("chronos", SYSTEM, _ask(universe, recent, topic, problem), Development)
            if not (problem := self.objection(universe, thing, recent)):
                break
            log.info("not taken into the chronicle: %s (%s)", thing.statement, problem)
        else:
            return None
        cause = recent[thing.because]["seq"] if 0 <= thing.because < len(recent) else None
        with self.archive.time(universe["id"]) as time:
            state, day = time.clock["state"], time.clock["day"]
            place = self.setting(universe)
            by = {"good": 25, "bad": -25, "mixed": 5}[thing.effect]
            level = {"economy": "prosperity", "politics": "order", "culture": "trust", "technology": "learning", "environment": "land"}[thing.domain]
            known = [*state["standing"], *state["prices"], place.capital, *place.names]
            draft = Draft(2, thing.headline.strip(" ."), _finished(thing.statement), [name for name in known if name.lower() in thing.statement.lower()][:4],
                          [["level", level, by]])
            event = simulate._event(state, day, "development", thing.domain, draft, cause, origin="model")
            if not simulate.sound(place, state, event):
                return None
            apply(state, event)
            time.happen([event], [])
            time.save(state, day)
        return event

    @staticmethod
    def _topic(universe: dict) -> str:
        """A small model has a few favourite subjects. So dice choose one from what there is."""
        world, dice = universe["genesis"], Dice(universe["seed"])
        about = [*(one["name"] for one in [*world["institutions"], *world.get("peoples", [])]), *world.get("customs", []), *world.get("technology", []),
                 "schools", "neighbours", "marriages", "repairs", "sleep and work", "food", "clothing", "how people greet each other", "a building",
                 "children's games", "a map", "an old law", "travellers", "a profession", "gardens", "noise"]
        return dice.pick(about, "topic", universe["now"]["day"])

    def objection(self, universe: dict, thing: Development, recent: list[dict]) -> str:
        """Why something cannot have happened, or an empty string."""
        said, now = _finished(thing.statement), universe.get("now", {})
        if len(said.split()) < 6 or not re.search(r"[.!]$", said):
            return "It has to be one finished sentence."
        facts = self.archive.founding_facts(universe["id"])
        if reason := Rules(universe, facts).contradicted(said):
            return f"That cannot be: {reason}"
        if any(int(year) > universe["year"] for year in re.findall(r"\b[1-9]\d{2,3}\b", said) if abs(int(year) - universe["year"]) < 300):
            return f"It is {universe['year']}. That has not happened yet."
        for name in now.get("out", []):
            if re.search(rf"\b{re.escape(name)}\b", said):
                return f"{name} can no longer do anything."
        if re.search(r"\b(died|dies|dead|death|resign\w*|appointed|elected|became (?:head|governor|president)|stepped down)\b", said, re.I) \
                or any(price["sign"] in said for price in now.get("prices", {}).values()):
            return "Not about offices, deaths or prices."
        words = stems(said)
        for old in [*(event["statement"] for event in self.archive.happenings(universe["id"], least=1, limit=150, newest=True)),
                    *(fact["statement"] for fact in facts), *universe["genesis"]["laws"]]:
            if len(words & stems(old)) >= 0.55 * len(words):
                return "Something like that is already known. Report something new."
        # Asked about alone, the inspection cannot tell a contradiction from its own confusion.
        company = [event["statement"] for event in recent[-3:]] or [universe["genesis"]["premise"]]
        return "It is against the laws." if said in doubt(self.model, universe["genesis"]["laws"], [*company, said], universe["year"]) else ""


class Lawful:
    """CANON's word on what the simulation comes up with: the rules that need no model."""

    def __init__(self, universe: dict):
        self.universe, self.dead, self.rules = universe, None, None

    def __call__(self, state: dict, event: dict) -> bool:
        if self.dead != len(state["dead"]):  # their names can no longer do anything
            self.dead = len(state["dead"])
            self.rules = Rules({**self.universe, "now": {"conditions": [_grave(name, self.universe["year"] + day // YEAR) for name, day in state["dead"].items()]}}, [])
        return not self.rules.sentence(event["statement"])


def _grave(name: str, year: int) -> dict:
    return {"who": name, "since": year,
            "cannot": r"\b(is|says|said|told|writes|works|lives|teaches|runs|still|today|will|tomorrow|next)\b",
            "unless": r"\b(named|portrait|statue|remembered|grave|buried|dead|died|late|memory|museum|if|once|was|had)\b",
            "law": f"{name} died in {year}."}


def present(universe: dict, place: Setting, state: dict, day: int) -> dict:
    """A copy of a universe with today's year, prices, posts and graves, in the shape the other engines read."""
    year = universe["year"] + day // YEAR
    dead = {name: universe["year"] + when // YEAR for name, when in state["dead"].items()}
    first = {price["statement"]: worded(price, state["prices"][thing]) for thing, price in place.prices.items()}
    holds = {holder: title for title, holder in state["posts"].items() if holder}
    held = {post["holder"]: title for title, post in place.posts.items()}
    people = []
    for person in universe["genesis"]["people"]:
        name, role = bare(person["name"]), person["role"]
        if name in dead:
            role = f"Died in {dead[name]}. {role}"
        elif name in holds and holds[name] != held.get(name):
            role = f"{holds[name]}. {role}"
        elif name in held and holds.get(name) != held[name]:
            role = f"Formerly {held[name]}"
        people.append({**person, "role": role})
    known = {bare(person["name"]) for person in people}
    people += [{"name": holder, "role": title} for holder, title in sorted(holds.items()) if holder not in known]
    usual = [line for line in checks(universe).get("always", [])]
    return {**universe, "year": year, "genesis": {**universe["genesis"], "people": people}, "now": {
        "day": day, "always": [first.get(line, line) for line in usual], "conditions": [_grave(name, when) for name, when in dead.items()],
        "out": [*dead, *place.silent], "roles": {person["name"]: person["role"] for person in people},
        "prices": {thing: {"sign": price["sign"], "value": state["prices"][thing]} for thing, price in place.prices.items()},
        "levels": state["levels"], "began": universe["year"]}}


def worded(price: dict, value: int) -> str:
    return price["statement"].replace(f"{price['sign']}{price['value']}", f"{price['sign']}{value}")


def changes(place: Setting, prices: dict, event: dict) -> list[tuple]:
    """What an event does to the facts, as orders for the archive: end one, add one. `prices` are those before it."""
    seq, day, year = event["seq"], event["day"], place.year + event["day"] // YEAR
    out: list[tuple] = []

    def end(subject: str, *attributes: str) -> None:
        out.append(("end", seq, day, subject, list(attributes)))

    def add(subject: str, attribute: str, value, statement: str) -> None:
        out.append(("add", seq, day, subject, attribute, str(value), statement))

    for effect in event["effects"]:
        match effect:
            case ["price", thing, value]:
                price = place.prices[thing]
                end(thing, price["attribute"])
                out.append(("restated", seq, day, f"{price['sign']}{prices[thing]}", thing.rpartition(" of ")[2]))
                prices[thing] = value
                add(thing, price["attribute"], f"{price['sign']}{value}", worded(price, value))
            case ["post", title, holder]:
                post = place.posts.get(title)
                if not holder:
                    out.append(("restated", seq, day, event["about"][0], title))
                of = post["of"] if post else next(name for name in place.institutions if title == f"Head of {the(name)}")
                if of:
                    end(of, post["attribute"] if post else "head")
                    if holder:
                        add(of, post["attribute"] if post else "head", holder, f"{holder} is {title}.")
                elif holder:
                    add(holder, "office", title, f"{holder} is {title}.")
                else:  # an office is a fact about whoever holds it
                    out.append(("vacate", seq, day, title))
            case ["dead", name]:
                end(name, "office", "occupation", "known as")
                add(name, "died", year, f"{name} died in {year}.")
            case ["rule", rule, by]:
                add(by, f"rule: {rule.lower()}", rule, f"A rule of {the(by)}: {rule[0].lower()}{rule[1:]}.")
            case ["repeal", rule]:
                out.append(("repeal", seq, day, f"rule: {rule.lower()}"))
            case ["fact", subject, attribute, value, statement]:
                add(subject, attribute, value or year, statement.replace("{year}", str(year)))
    return out


def _finished(text: str) -> str:
    text = " ".join(text.split())
    return text if re.search(r"[.!?]$", text) or len(text) > 195 else text + "."


def _ask(universe: dict, recent: list[dict], topic: str, problem: str) -> str:
    world, levels = universe["genesis"], universe["now"]["levels"]
    words = {"prosperity": ("Money is short", "Business is good"), "order": ("People are restless", "It is quiet"), "trust": ("Nobody trusts anybody", "People get along"),
             "learning": ("Little is being invented", "Everybody is tinkering"), "land": ("The land gives little", "The land gives plenty")}
    mood = ". ".join(words[level][value > 500] for level, value in levels.items() if abs(value - 500) > 50)
    return "\n\n".join(part for part in [
        f"{universe['name']}, in the year {universe['year']}. {world['premise'].strip()}", "Laws:\n" + "\n".join(f"- {law}" for law in world["laws"]),
        "Institutions: " + ", ".join(one["name"] for one in world["institutions"]), f"{mood}." if mood else "",
        "What happened last:\n" + "\n".join(f"{n}. {event['statement']}" for n, event in enumerate(recent)),
        problem and f"Your last report could not be used. {problem}", f"Report one more development. It has to do with: {topic}"] if part)
