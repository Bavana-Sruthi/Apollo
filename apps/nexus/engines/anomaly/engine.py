"""ANOMALY: what lies between universes.

Universes that are open touch others, and now and then something is in the wrong one. A visitor may come across it on a
page, in a letter, in a search or as a signal, keep it, and work out where it leads. Everything about it is
settled and proven by `mystery` beforehand and kept apart from the universes, which know nothing of it. What a
visitor is shown is laid over a page or put beside an answer at the moment it is shown.
"""
import logging
import re
from html import escape

from engines.anomaly import graph, mystery, puzzles
from engines.anomaly.graph import edge
from engines.canon.recall import stems
from engines.canon.rules import Rules, checks
from engines.chronos.world import Dice, bare, date_of
from engines.genesis.coordinates import seed_of
from engines.genesis.identity import identity
from models.dressing import Dressing
from services.archive import Archive
from services.between import Between
from services.llm import Model

log = logging.getLogger("uvicorn.error")

RESERVED = {"U-00000", "U-00001"}
SOME = 60  # of 100 universes that touch another, how many bring a mystery with them. The first always does.
WISHES = [
    "the place {thing} was made for, where everybody has always known that there are other worlds and thinks it bad manners to mention them",
    "a place where somebody is missing {thing} and has left the light on for it ever since",
    "the place where {thing} is perfectly ordinary, and everything that is ordinary elsewhere is kept in a museum",
    "a place that was forgotten by all the others at once, and has been getting on with things, and where {thing} came from",
    "a place whose people take turns remembering the other worlds, one of them each year, and which has lost {thing}",
]
MARGINS = ["In the margin, in another hand:", "Under the last line, in a different ink:", "This part of the page does not belong to it:",
           "Somebody has written here:", "It is not in the page. It is between the lines:"]
TITLES = ["The one with the {thing}", "What the {thing} knows", "A {thing}, elsewhere", "Concerning the {thing}", "The {thing} again"]
# What a telling must not contain, as it could be taken for a clue.
TELLING = re.compile(r"\d|U-|\b(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|first|second|third|fourth|fifth|last|before|after|between|next|twice|"
                     r"double|half|sum|total|figure|number|digit|AI|clue|puzzle|mystery|quest|solve\w*|solution|player|game)\b", re.I)

SYSTEM = """You write a line or two about an object that is in the wrong world, for somebody's private journal.
- Quiet, exact and a little uneasy. What it looks like, what it does to a room. Nothing is explained.
- No people by name, no places, no numbers, no advice, no questions to the reader.
- Never mention clues, puzzles, games, stories, AI, or our own world."""


class Anomaly:
    def __init__(self, archive: Archive, model: Model, meaning, seed: int | None = None):
        self.archive, self.model, self.meaning = archive, model, meaning
        self.between = Between(archive, seed)

    # The multiverse

    def join(self, universe: dict) -> None:
        """Opens a universe to the others. What it touches, and whether it brings a mystery, is settled now."""
        if self.between.is_open(universe["id"]):
            return
        multiverse, origin = self.between.seed(), self.between.hidden_at(universe["id"])
        face = self.face(universe)
        with self.between.joining() as joining:
            nodes = joining.lean()
            if any(node["id"] == universe["id"] for node in nodes):
                return
            joined = nodes[-1]["joined"] + 1 if nodes else 1
            node = {"id": universe["id"], "joined": joined, "seed": universe["seed"], "face": face, "out_of": origin and origin["number"],
                    "thin": bool(origin) or graph.thin(universe["seed"], multiverse)}
            joining.add_node(node)
            pairs = graph.touches(node, nodes, multiverse)
            for a, b in pairs:
                joining.connect(a, b, "touch")
            if origin:
                last = origin["structure"]["stages"][1]["answer"].rpartition(", ")[2]
                joining.connect(*edge(universe["id"], last), "origin", detail={"thing": origin["structure"]["artifact"]}, mystery=origin["number"], found=True)
                self._opened(origin["number"], joining)
            if pairs:
                self._bring(joining, multiverse, node, pairs)

    @staticmethod
    def _opened(number: int, joining) -> None:
        joining.db.execute("UPDATE mysteries SET opened_at = now() WHERE number = %s AND opened_at IS NULL", (number,))

    def _bring(self, joining, multiverse: int, node: dict, pairs: list) -> None:
        """A mystery between a new universe and what it touches, if chance has it."""
        number = joining.count() + 1
        dice = Dice(multiverse)
        if number > 1 and dice.roll(100, "brings", node["seed"]) >= SOME:
            return
        beside = [a if b == node["id"] else b for a, b in pairs]
        nearest = beside[0]
        further = [one for one in joining.neighbours(nearest) if one != node["id"]] + beside[1:]
        worlds = [nearest, node["id"], *([dice.pick(sorted(set(further)), "third", node["seed"])] if further and dice.roll(2, "three", node["seed"]) else [])]
        faces, avoided = {**joining.faces(worlds), node["id"]: node["face"]}, []

        def taken(place: str) -> bool:
            if place in RESERVED or joining.is_hidden(place):
                return True
            if joining.is_lived_in(place):  # by chance, so it has to be remembered if this is ever worked out again
                avoided.append(place)
                return True
            return False

        # If the third one will not carry it, the two that touch may.
        shapes = mystery.SHAPES if number > 1 else mystery.SHAPES[:1]  # the first anybody meets is of the plainest kind
        for some in ([worlds, worlds[:2]] if len(worlds) > 2 else [worlds]):
            if made := mystery.compose(multiverse, number, [faces[world] for world in some], taken, self._fits(faces), shapes):
                joining.add_mystery(made, wish_of(multiverse, made), avoided)
                for a, b, kind, detail in crossings(made):
                    joining.connect(a, b, kind, f"mystery {number}", detail, number)
                log.info("something is in the wrong place: mystery %d, between %s", number, ", ".join(made["worlds"]))
                return

    def face(self, universe: dict) -> dict:
        """What can be seen of a universe from outside. Only what was there when it was found, and nobody who is
        gone: this is all that a mystery is ever made of."""
        gone = {bare(one["who"]) for one in checks(universe).get("conditions", [])}
        names = [bare(one["name"]) for one in universe["genesis"]["people"]]
        facts = self.archive.first_facts(universe["id"])
        return {"id": universe["id"], "name": universe["name"], "seed": universe["seed"], "people": [n for n in dict.fromkeys(names) if n not in gone],
                "sites": [site["host"] for site in self.archive.sites(universe["id"])[:6]], "institutions": [one["name"] for one in universe["genesis"]["institutions"]],
                "laws": " ".join(universe["genesis"]["laws"]), "canon": [fact["statement"] for fact in facts],
                "facts": [[fact["subject"], fact["attribute"], fact["value"]] for fact in facts], "checks": checks(universe), "year": universe["year"]}

    @staticmethod
    def _fits(faces: dict[str, dict]):
        """CANON's word on what a clue says about somebody."""
        rules: dict[str, Rules] = {}

        def fits(universe_id: str, said: str) -> bool:
            if universe_id not in rules:
                face = faces[universe_id]
                facts = [{"subject": s, "attribute": a, "value": v, "statement": statement} for (s, a, v), statement in zip(face["facts"], face["canon"])]
                rules[universe_id] = Rules({"id": "", "year": face["year"], "genesis": {"checks": face["checks"]}}, facts)
            return not rules[universe_id].contradicted(said)

        return fits

    def verify(self) -> dict:
        """Works everything out again from the seed and the order universes joined in, and proves every mystery anew."""
        nodes, multiverse = self.between.nodes(), self.between.seed()
        saved, kept = [row for row in self.between.connections() if row["kind"] == "touch"], {row["number"]: row for row in self.between.mysteries()}
        replayed = replay(multiverse, nodes, kept, self._fits)
        faces = {node["id"]: node["face"] for node in nodes}
        return {"universes": len(nodes), "mysteries": len(kept), "same_connections": sorted((r["a"], r["b"]) for r in saved) == sorted(replayed["touching"]),
                "same_mysteries": {n: row["structure"] for n, row in kept.items()} == replayed["mysteries"],
                "flaws": [f"mystery {n}: {flaw}" for n, row in kept.items() for flaw in mystery.flaws(row["structure"], faces)]}

    # The atlas

    def atlas(self) -> dict:
        """What a visitor knows of how things hang together, and where something can be heard."""
        found, open_ones = self.between.connections(found=True), {row["id"] for row in self.between.rows("SELECT universe_id AS id FROM nodes")}
        return {
            "open": sorted(open_ones),
            "connections": [{"a": row["a"], "b": row["b"], "kind": row["kind"], "said": saying(row)} for row in found],
            "signals": sorted({row["universe_id"] for row in self.between.within_reach(channel="signal")}),
            "clusters": graph.clusters(graph.neighbours((row["a"], row["b"]) for row in found)),
        }

    def route(self, a: str, b: str) -> list[str] | None:
        """The shortest way between two universes by what a visitor has found."""
        return graph.route(graph.neighbours((row["a"], row["b"]) for row in self.between.connections(found=True)), a, b)

    # Finding things

    def _shown(self, row: dict) -> dict:
        return {"mystery": row["mystery"], "n": row["n"], "text": mystery.told(row["clue"]), "kept": row["found_at"] is not None, "sigil": self.sigil(row["mystery"])}

    def sigil(self, number: int) -> str:
        """Every trace of a mystery carries the sigil of the place it leads to."""
        return self._sigil(self.between.mystery(number))

    @staticmethod
    def _sigil(row: dict) -> str:
        return identity(seed_of(row["hidden"], row["wish"]))["sigil"]

    def lay_over(self, universe: dict, address: str, html: str) -> str:
        """The page as it is seen, with what does not belong to it. The page itself is not changed."""
        if "/" in address or not (rows := self.between.on_page(universe["id"], address)):
            return html
        rules = Rules(universe, [])
        for row in rows:
            if row["channel"] == "letter":
                keeper = next((one for one in self.archive.inhabitants(universe["id"]) if one["keeper"] and one["host"] == address), None)
                if not keeper or not rules.silenced(keeper["name"]):
                    continue  # whoever answers there can still be asked
            html = insert(html, trace(self._shown(row)), Dice(row["mystery"]).roll(1000, address, row["n"]))
        return html

    def strays(self, universe_id: str, query: str) -> list[dict]:
        """What a search brings up that is not in this universe's index, or in it at all."""
        asked = stems(query)
        return [self._shown(row) for row in self.between.within_reach(universe_id, "search") if stems(row["keyword"]) <= asked]

    def beside(self, universe: dict, person: dict, asked: str) -> dict | None:
        """What comes with an answer from whoever keeps a site, if they were asked about the right thing. They
        did not write it and do not know it is there."""
        if not person["keeper"]:
            return None
        for row in self.between.within_reach(universe["id"], "letter"):
            if row["host"] == person["host"] and stems(row["keyword"]) <= stems(asked):
                self.keep(universe, row["mystery"], row["n"])
                return {**self._shown(row), "kept": True}
        return None

    def listen(self, universe: dict) -> dict | None:
        """Something that is being transmitted from a universe, and is not from there."""
        for row in self.between.within_reach(universe["id"], "signal"):
            self.keep(universe, row["mystery"], row["n"])
            return {**self._shown(row), "kept": True}
        return None

    def keep(self, universe: dict, number: int, n: int) -> bool:
        """Puts something in the journal. Only what can be found by now can be kept, whoever asks."""
        if not self.between.keep(number, n, universe.get("now", {}).get("day")):
            return False
        clue = self.between.mystery(number)["structure"]["clues"][n]
        self._reveal_between([universe["id"], *re.findall(r"U-\d{5}", mystery.told(clue))])
        return True

    def _reveal_between(self, universes: list[str]) -> None:
        """Whoever reads of two universes in one place learns that there is a way between them."""
        around = graph.neighbours(self.between.touching())
        for other in dict.fromkeys(universes[1:]):
            way = graph.route(around, universes[0], other) or []
            steps = [edge(a, b) for a, b in zip(way, way[1:])]
            self.between.reveal(steps, ["touch"])
            for a, b in steps:
                self._compare(a, b)

    def _compare(self, a: str, b: str) -> None:
        """The most alike that has happened in two universes that turned out to be connected."""
        if any(row["kind"] == "parallel" and (row["a"], row["b"]) == (a, b) for row in self.between.connections(found=True)):
            return
        if best := parallel(self._past(a), self._past(b), self.meaning):
            here, there = best
            self.between.add_parallel(a, b, f"{here['when']}/{there['when']}", {"in_a": here, "in_b": there})

    def _past(self, universe_id: str) -> list[dict]:
        universe = self.archive.universe(universe_id)
        told = [{"year": event["year"], "what": event["event"], "kind": None, "when": f"y{event['year']}"} for event in universe["genesis"]["history"]]
        for event in self.archive.happenings(universe_id, least=2, limit=300, newest=True):
            told.append({"year": date_of(universe["year"], event["day"])[0], "what": event["statement"], "kind": event["kind"], "day": event["day"], "when": f"e{event['seq']}"})
        return told

    def also(self, universe_id: str, name: str) -> str | None:
        """Who somebody is elsewhere, if that has been found out. It is all that ever reaches them of it."""
        for row in self.between.doubles_of(universe_id, bare(name)):
            return next(one for one in (row["detail"]["in_a"], row["detail"]["in_b"]) if one != bare(name))
        return None

    # The journal

    def journal(self) -> dict:
        return {"threads": [self._thread(row) for row in self.between.begun()], "notes": self.between.notes()}

    def _thread(self, row: dict) -> dict:
        """What a visitor has of one mystery. Nothing they have not found or concluded is in it."""
        made, number, drawn = row["structure"], row["number"], row["drawn"]
        dressing = row["dressing"] or {"title": Dice(number).pick(TITLES, "title").format(thing=made["thing"]), "account": "", "whisper": ""}
        found = [{**one, "text": mystery.told(made["clues"][one["n"]]), "stage": made["clues"][one["n"]]["stage"]} for one in self.between.found(number)]
        stages = []
        for n, stage in enumerate(made["stages"][:drawn + 1]):
            begun = n < drawn or any(one["stage"] == n for one in found)
            stages.append({"n": n, "kind": stage["kind"], "question": question(made, n), "options": stage.get("options", []) if stage["kind"] != "figures" else [],
                           "lists": [list(one) for one in stage["traits"]] if stage["kind"] == "whose" else [], "answer": stage["answer"] if n < drawn else None, "begun": begun,
                           "leads": mystery.opening(made, n) if n and n <= drawn else []})
        return {"number": number, "title": dressing["title"], "account": dressing["account"], "whisper": dressing["whisper"], "told": row["dressing"] is not None,
                "artifact": made["artifact"], "sigil": self._sigil(row), "found": found, "stages": stages, "opened": made["hidden"] if row["opened_at"] else None}

    def conclude(self, number: int, answer: str) -> str:
        """Writes a conclusion into the journal. `holds`, `fades` if it is wrong, or `early` if nobody could know yet."""
        row = self.between.mystery(number)
        found = self.between.found(number) if row else []
        if not found:
            return "early"
        made, drawn = row["structure"], self.between.drawn(number)
        if drawn >= len(made["stages"]):
            return "holds"
        stage = made["stages"][drawn]
        if mystery.concluded(stage, self._known(made, found, drawn)) != {stage["answer"]}:
            return "early"
        if answer.strip().upper() != stage["answer"].upper():
            return "fades"
        self.between.conclude(number, drawn)
        kinds = {"whose": ["double"], "testimony": ["double"], "order": ["artifact"], "table": ["artifact"]}.get(stage["kind"])
        if kinds:
            self.between.reveal([(a, b) for a, b, *_ in crossings(made)], kinds, number)
        return "holds"

    @staticmethod
    def _known(made: dict, found: list[dict], stage: int) -> list:
        return [made["clues"][one["n"]]["constraint"] for one in found if made["clues"][one["n"]]["stage"] == stage]

    def tune(self, universe_id: str) -> tuple[bool, str] | None:
        """For somebody tuning to a place: None if there is nothing special about it. Otherwise whether it answers,
        and what to look for there or what to say."""
        row = self.between.hidden_at(universe_id)
        if not row:
            return None
        made, found = row["structure"], self.between.found(row["number"])
        drawn = self.between.drawn(row["number"])
        if drawn < len(made["stages"]) and not (drawn == len(made["stages"]) - 1 and self.conclude(row["number"], universe_id) == "holds"):
            return False, (f"Something is at {universe_id}. It does not answer." if not found else
                           f"Something is at {universe_id}. It does not answer, as if it could tell that you are guessing.")
        return True, row["wish"]

    def is_hidden(self, universe_id: str) -> bool:
        return self.between.hidden_at(universe_id) is not None

    # How it is told

    def may_dress(self, number: int) -> bool:
        row = self.between.mystery(number)
        return bool(row) and row["dressing"] is None and bool(self.between.found(number))

    def dress(self, number: int) -> bool:
        """Has the model tell of the artifact, once. It is given the artifact and nothing else, so it can give nothing away."""
        if not self.may_dress(number):
            return False
        made = self.between.mystery(number)["structure"]
        for _ in range(3):
            told, _model = self.model.ask("anomaly", SYSTEM, f"The object: {made['artifact']}.\n\nWrite what the journal says about it.", Dressing)
            if not objection(told, made):
                self.between.dress(number, told.model_dump())
                return True
        self.between.dress(number, {"title": Dice(number).pick(TITLES, "title").format(thing=made["thing"]), "account": "", "whisper": ""})
        return False


def objection(told: Dressing, made: dict) -> str:
    """Why a telling cannot be used: it says something that could be taken for a clue."""
    text = f"{told.title} {told.account} {told.whisper}"
    if bad := TELLING.search(text):
        return f"it says {bad[0]!r}"
    names = [word for stage in made["stages"] for option in stage.get("options", []) for word in re.findall(r"\w{4,}", option)]
    if any(re.search(rf"\b{re.escape(name)}\b", text) for name in names if name[0].isupper()):
        return "it names somebody"
    if any(len(stems(trait) & stems(text)) >= 2 for trait in sum(made["stages"][0].get("traits", []), [])):
        return "it could be about somebody"
    return "" if told.title.strip() and len(told.title.split()) <= 8 and re.search(r"[.!]\s*$", told.account) else "it is not finished"


def replay(multiverse: int, nodes: list[dict], kept: dict[int, dict], fits) -> dict:
    """The connections and mysteries that follow from a seed and the order in which universes joined."""
    engine, touching, mysteries, hidden = object.__new__(Anomaly), [], {}, {}

    class Again:
        """Stands in for the database while everything is worked out once more."""

        def __init__(self, before: list[dict]):
            self.before = before

        def count(self):
            return len(mysteries)

        def neighbours(self, universe_id):
            return sorted({a if b == universe_id else b for a, b in touching if universe_id in (a, b)})

        def faces(self, ids):
            return {node["id"]: node["face"] for node in self.before if node["id"] in ids}

        def is_hidden(self, place):
            return place in hidden or any(node["id"] == place for node in self.before)

        def is_lived_in(self, place):
            return place in kept.get(len(mysteries) + 1, {}).get("avoided", [])

        def add_mystery(self, made, *_):
            mysteries[made["number"]] = made
            hidden[made["hidden"]] = made["number"]

        def connect(self, *_, **__):
            pass

    engine._fits = fits
    for n, node in enumerate(nodes):
        pairs = graph.touches(node, nodes[:n], multiverse)
        touching += pairs
        if pairs:
            engine._bring(Again(nodes[:n + 1]), multiverse, node, pairs)
    return {"touching": touching, "mysteries": mysteries}


def wish_of(multiverse: int, made: dict) -> str:
    return Dice(multiverse).pick(WISHES, "wish", made["number"]).format(thing=made["artifact"])


def crossings(made: dict) -> list[tuple[str, str, str, dict]]:
    """What a mystery says about two universes at once: who is in both, and what went from one to another."""
    whose, order = made["stages"][0], made["stages"][1]
    first, second = whose["at"]
    a, b = edge(first, second)
    out = [(a, b, "double", {"in_a": whose["known"] if a == first else whose["answer"], "in_b": whose["answer"] if a == first else whose["known"],
                             **({"mark": whose["traits"][1][whose["mark"]]} if "traits" in whose else {})})]
    been = order["at"]
    return out + [(*edge(x, y), "artifact", {"thing": made["artifact"]}) for x, y in zip(been, been[1:])]


def saying(row: dict) -> str:
    """A connection in words."""
    detail = row["detail"]
    match row["kind"]:
        case "touch":
            return "They lie side by side."
        case "double":
            return f"{detail['in_a']} and {detail['in_b']} are the same person."
        case "artifact":
            return f"{detail['thing'][0].upper()}{detail['thing'][1:]} has been in both."
        case "origin":
            return "One was found by way of the other."
        case "parallel":
            return f"{detail['in_a']['year']}: {detail['in_a']['what']} / {detail['in_b']['year']}: {detail['in_b']['what']}"
    raise ValueError(row["kind"])


def parallel(here: list[dict], there: list[dict], meaning) -> tuple[dict, dict] | None:
    """The two most alike things in two histories, if any are alike at all. The same kind of event within a
    few weeks of the same day counts for more than anything two chroniclers have written."""
    best, score = None, 0.0
    vectors = {id(event): meaning.of(event["what"]) for event in [*here, *there] if event["kind"] is None}
    for one in here:
        for other in there:
            if one["kind"] and one["kind"] == other["kind"]:
                near = 1 - abs(one["day"] - other["day"]) / 60
            elif one["kind"] is None and other["kind"] is None and vectors[id(one)] and vectors[id(other)]:
                near = sum(x * y for x, y in zip(vectors[id(one)], vectors[id(other)])) - 0.1
            else:
                continue
            if near > max(score, 0.35):
                best, score = (one, other), near
    return best


def question(made: dict, stage: int) -> str:
    """What there is to find out, with everything that has to be known to work it out."""
    if stage == 0:
        whose = made["stages"][0]
        count = puzzles.COUNTS[len(whose["options"])]
        if whose["kind"] == "testimony":
            return (f"{whose['known']} of {whose['at'][0]} is somebody in {whose['at'][1]} as well. There are {count} it could be, and all of them know who. "
                    "One of them, and only one, says nothing that is true.")
        return (f"{whose['known']} of {whose['at'][0]} is somebody in {whose['at'][1]} as well. There are {count} it could be. Each of them has one of these habits "
                f"and one of these marks, and no two have the same.")
    if stage == 1 and made["stages"][1]["kind"] == "table":
        seated = made["stages"][1]
        return (f"{puzzles.COUNTS[len(seated['options'])].capitalize()} sit evenly around a table, all facing the middle. {seated['options'][seated['gave']]} had {made['artifact']}, and it went "
                "straight across. Who has it now?")
    if stage == 1:
        return (f"{puzzles.COUNTS[len(made['stages'][1]['options'])].capitalize()} have had {made['artifact']}, one after another, and each of them once. "
                "Who had it last?")
    return "Five figures, the way places are written on this instrument. Whoever knows them all can tune to it."


def trace(shown: dict) -> str:
    """Something on a page that is not of it. The colours are the page's own; nothing else about it is."""
    margin = Dice(shown["mystery"]).pick(MARGINS, "margin", shown["n"])
    kept = "opacity:.55" if shown["kept"] else "animation:stray 3.7s ease-in-out infinite alternate"
    return (f'<aside class="stray" style="all:revert;display:flex;gap:.9em;align-items:flex-start;max-width:34em;margin:1.8em 0 1.8em 1.2em;'
            f'font:italic 1.02em/1.5 Georgia,serif;transform:rotate(-.6deg);{kept}">'
            f'<style>@keyframes stray{{from{{opacity:.35}}to{{opacity:1}}}}@media(prefers-reduced-motion:reduce){{.stray{{animation:none!important}}}}</style>'
            f'<svg viewBox="0 0 100 100" width="44" height="44" fill="none" stroke="currentColor" stroke-width="4" aria-hidden="true" style="flex:none">'
            f'<path d="{escape(shown["sigil"], quote=True)}"/></svg><span>{escape(margin)}<br>'
            f'<a href="anomaly:{shown["mystery"]}.{shown["n"]}" style="color:inherit;text-decoration:none;border-bottom:1px dotted">{escape(shown["text"])}</a></span></aside>')


def insert(html: str, piece: str, where: int) -> str:
    """Somewhere between two paragraphs, and always in the same place."""
    start = html.find("<main") + 1
    ends = [found.end() for found in re.finditer(r"</p>|</section>", html) if found.end() > start
            and not re.search(r"<(?:table|ul|ol|header|nav|footer|figure)\b(?!.*</(?:table|ul|ol|header|nav|footer|figure)>)", html[start:found.end()], re.S)]
    at = ends[where % len(ends)] if ends else len(html)
    return html[:at] + piece + html[at:]
