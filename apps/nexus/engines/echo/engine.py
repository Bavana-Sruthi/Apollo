"""ECHO: the people of a universe, and what passes between them and a visitor.

Somebody is found on a page, and becomes a person when a visitor first writes to them. From then on
they have a name, work, opinions, ties, and a fixed idea of what they know. What they write is only
ever theirs: it is kept with the correspondence, and never becomes a fact about the world.
"""
import re
from collections.abc import Callable

from engines.canon.recall import relevant, stems
from engines.canon.rules import Rules, quantities
from engines.echo import prompts
from engines.echo.knowledge import acquaint, alike, recall, tidings
from engines.genesis.coordinates import locate
from engines.loom import theme as themes
from engines.loom.theme import chance
from engines.loom.render import post_parts
from engines.oracle.engine import body
from engines.weaver.engine import sentences
from models.people import Persona, Recollection
from services.archive import Archive
from services.llm import Model, ModelProblem
from services.sanitize import read

MEDIUMS = {"ledger": "portal", "bureau": "portal", "reference": "portal", "timetable": "portal", "board": "message"}
DESKS = {"portal": "Enquiries desk", "message": "Whoever runs this place", "letter": "Whoever keeps this site"}
RECENT = 6  # messages somebody has word for word in mind
UNSUMMARIZED = 10  # with more than this, the older ones are summed up
# What nobody in any world would write, but a language model might.
OUT_OF_THE_WORLD = re.compile(
    r"\b(AI|A\.I\.|[Aa]rtificial intelligence|[Ll]anguage model|[Cc]hatbot|(?:virtual|digital|AI) assistant|fictional|[Rr]ole-?play\w*|"
    r"in character|OpenAI|Alibaba|Qwen)\b")
# Said back to a visitor who used such a word, it is only strange if they claim it.
CLAIMED = re.compile(r"\b(?:I am|I['’]m|as)\s+(?:an?|the|just an?|only an?|your)\s+(?:\w+\s+)?(?:AI|A\.I\.|artificial|language model|"
                     r"chatbot|(?:virtual|digital) assistant|fictional|program)\b", re.I)
# How people say something lasting about themselves.
OF_THEMSELVES = re.compile(
    r"\bI(?:['’]m| am| was born| grew up| live| work| keep| own| have (?:a|an|two|three|four|no)| collect| make| love| like| hate| fear| come from| used to)\b|"
    r"\bmy (?:name|work|job|home|house|village|town|mother|father|parents|sister|brother|wife|husband|partner|child|children|son|daughter|"
    r"friend|dog|cat|garden|shop)\b", re.I)
PASSING = re.compile(r"\?|\b(?:today|now|this (?:morning|week)|sorry|afraid|sure|looking for|writing|asking|wondering)\b", re.I)
CALLED = re.compile(r"\b(?:[Mm]y name is|[Cc]all me|I am called|I['’]m called)\s+((?:[A-ZÀ-Þ][\w'’-]+)(?:\s[A-ZÀ-Þ][\w'’-]+)?)")
FOREIGN = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]")  # Qwen now and then slips into Chinese
# Nor would somebody with a life of their own write this to a stranger.
SERVILE = re.compile(r"\b(how (?:can|may) I (?:help|assist)|(?:happy|glad|here) to (?:help|assist)|feel free to|let me know if|"
                     r"(?:do not|don['’]t) hesitate to)\b", re.I)
SENTENCE = re.compile(r"\s*\S.*?[.!?…][\"'”’)]*(?=\s)\s*", re.S)


class Nobody(Exception):
    """There is no such person, or no answer to be had from them."""


class OutOfTheWorld(Exception):
    """Nobody who lives there would write that."""


class Repeating(Exception):
    """There was nothing in it that they have not written before."""


def _plain(sentence: str) -> str:
    return " ".join(re.findall(r"\w+", sentence.lower()))


def _of_mine(text: str) -> set[str]:
    """Whatever somebody says of themselves, as runs of four words: "i keep bees on"."""
    words = re.findall(r"[\w'’]+", text.lower())
    return {" ".join(words[at:at + 4]) for at in range(len(words) - 3) if words[at] in ("i", "my")}


ASKED_AGAIN = re.compile(r"\b(do you remember|remember (?:me|my|what|that|who)|remind me|(?:say|tell me) (?:that|it) again|repeat (?:that|it|yourself)|did you (?:say|tell|write))\b", re.I)
OF_THEM = re.compile(r"\b(who (?:are you|you are)|your (?:work|name|job|trade)|what do you do)\b", re.I)
# For when nothing that came to mind could be said. Better a short answer than none.
AT_A_LOSS = ["I have nothing to say to that.", "I would not know what to answer.", "Let us talk about something else.", "That is not a thing one is asked here."]


def _said_before(plain: str, before: list[str], just_now: list[str], asked: str) -> bool:
    """A small model copies its own turns of phrase until they are all it says. Repeating oneself is
    only natural if it answers the question."""
    if plain in just_now:
        return True
    about = {word for word in stems(asked) if len(word) > 2}
    if len(stems(plain) & about) >= min(1 if ASKED_AGAIN.search(asked) else 2, len(about)) > 0:  # one word is not enough: in a world of dreams every sentence has a dream in it
        return False
    words = set(plain.split())
    return any(len(words & old) >= 0.6 * len(words | old) for old in map(lambda one: set(one.split()), before))


def _opening(plain: str) -> str:
    """How a sentence begins. Everybody may say often that they do not know."""
    words = plain.split()
    return "" if len(words) < 5 or re.match(r"i (?:don t|do not|cannot|can t) ", plain) else " ".join(words[:4])


# Amounts that are about the world and not about somebody's day.
OF_THE_WORLD = ("year", "percent", "people", "interval", "nights", "degrees")
UNSURE = re.compile(r"\b(heard|think|believe|not sure|supposedly|apparently|perhaps|maybe|might|guess|suppose|they say|(?:is|was|are) said|told|rumou?r|don['’]?t know|do not know|if)\b", re.I)


def _made_up(sentence: str, grounds: dict[str, list[str]]) -> bool:
    """Whether it states a figure about the world, as if it were so, that is in nothing they know. They may guess, but
    not without saying so, and what they say of themselves is theirs."""
    for part in re.split(r",? but |;|—", sentence):  # "It was founded in 1987, but I don't know by whom" is sure of the year
        if not UNSURE.search(part) and not re.search(r"\b(?:I|my|we|our)\b", part, re.I):
            said = quantities(part)
            if any(value not in grounds.get(unit, ()) for unit in OF_THE_WORLD for value in said.get(unit, ())):
                return True
    return False


def _whole(text: str) -> str:
    """Without the sentence that did not fit any more."""
    return text if re.search(r"[.!?…]\W*$", text) else (re.match(r".*[.!?…]", text, re.S) or [text])[0]


def _bare(name: str) -> str:
    return re.sub(r"^(?:Dr|Doctor|Governor|Professor|Captain|Judge)\.? ", "", name)


class Echo:
    def __init__(self, archive: Archive, model: Model, meaning, beside: Callable[[dict, dict, str], dict | None] = lambda *_: None,
                 also: Callable[[str, str], str | None] = lambda *_: None):
        """`beside` says what comes with an answer that whoever answers did not write, and `also` who somebody is
        elsewhere. Both know of more than one universe, which nothing in here does."""
        self.archive, self.model, self.meaning, self.beside, self.also = archive, model, meaning, beside, also

    # Who can be written to

    def around(self, universe: dict, page: dict) -> dict:
        """Everybody a page leads to: whoever answers for the site, and the people it names."""
        site = self.archive.site_of(page["id"])
        medium = MEDIUMS.get(self._layout(universe, site), "letter")
        met = {one["name"].lower(): one for one in self.archive.inhabitants(universe["id"])}
        keeper = next((one for one in met.values() if one["keeper"] and one["site_id"] == site["id"]), None)
        found = [{"name": keeper["name"] if keeper else None, "role": keeper["occupation"] if keeper else DESKS[medium],
                  "medium": medium, "id": keeper and keeper["id"], "silent": None}]
        rules, text = Rules(universe, []), read(page["html"])[1]
        cast = {one["name"]: one["role"] for one in universe["genesis"]["people"]}
        cast |= {one["name"]: one["occupation"] for one in met.values() if one is not keeper}
        for name, role in cast.items():
            if re.search(rf"\b{re.escape(_bare(name))}\b", text):
                known = met.get(name.lower())
                found.append({"name": name, "role": role, "medium": known["medium"] if known else "letter",
                              "id": known and known["id"], "silent": rules.silenced(name)})
        for name in self.archive.posters(page["id"], post_parts):
            if _bare(name).lower() not in {_bare(one["name"] or "").lower() for one in found}:
                known = met.get(name.lower())
                found.append({"name": name, "role": "Writes here", "medium": "message", "id": known and known["id"],
                              "silent": rules.silenced(name)})
        return {"site_name": site["name"], "people": found[:7]}

    def _layout(self, universe: dict, site: dict) -> str:
        look = site["theme"] or themes.choose(site["host"], site["name"], site["description"], site["style_notes"],
                                              site["style_notes"].partition(".")[0], universe["genesis"].get("identity"))
        return look["layout"]

    def meet(self, universe: dict, page: dict, name: str | None) -> dict:
        """Somebody found on a page. The first time, this is when they become who they are."""
        with self.archive.writing(universe["id"], f"@{(name or page['address'].partition('/')[0]).lower()}"):
            people = self.around(universe, page)["people"]
            found = people[0] if name is None else next((one for one in people if one["name"] == name), None)
            if not found or found["silent"]:
                raise Nobody(found["silent"] if found else "Nobody by that name is known there.")
            if not found["id"]:
                found["id"] = self._become(universe, page, found, keeper=name is None)
        return self.view(self.archive.inhabitant(universe["id"], found["id"]))

    def _become(self, universe: dict, page: dict, found: dict, keeper: bool) -> int:
        universe_id, site, name = universe["id"], self.archive.site_of(page["id"]), found["name"]
        people = {one["name"]: one["role"] for one in universe["genesis"]["people"]}
        people |= {one["name"]: f"{one['occupation']} at {one['site_name']}" for one in self.archive.inhabitants(universe_id)}
        work = prompts.job(universe_id, site["host"], self._layout(universe, site))
        said_of = self.archive.ties_to(universe_id, name) if name else []
        role = "" if found["role"] == "Writes here" else people.get(name, "")
        if found["role"] == "Writes here":
            role = f"They post on {site['name']}, where they wrote: \"{self._wrote(page, name)}\""
        others = [f"{other}: {what}" for other, what in people.items() if other != name][:8]
        # In a found universe names have a sound of their own. Elsewhere, dice keep them from being the same few.
        spare = [other for other in self._names(universe) if other not in people] if universe["genesis"].get("identity") else []
        initials = chance("initials", universe_id, site["host"]).sample("ABCDEFGHIJKLMNOPRSTVW", 2)
        calling = (f"Their name is {spare[0]}." if spare else f"Names there are like {', '.join([*people][:5])}. "
                   f"Theirs is a new one: the first name starts with {initials[0]} and the last with {initials[1]}.")
        bearing, problem = prompts.bearing(universe_id, name or site["host"]), ""
        for attempt in range(3):
            persona, _ = self.model.ask("echo", prompts.CASTING, prompts.casting(
                universe, site, name, role, work, calling, others, said_of, bearing, problem), Persona)
            full = name or (spare[0] if spare else "") or " ".join(persona.name.split()).strip(" .\"'")
            if name or (len(full.split()) > 1 and full.lower() not in {other.lower() for other in people}):
                break
            problem = f"{full} is somebody else. This is a new person with a new name."
        else:
            full = next(other for other in self._names(universe) if other not in people)
        occupation = people[name] if name in people else f"{work[0].upper()}{work[1:]}" if keeper else persona.occupation
        details = {**persona.model_dump(exclude={"name", "occupation", "ties"}), "temper": bearing[0], "manner": bearing[1]}
        ties = [tie.model_dump() for tie in persona.ties if tie.name in people and tie.name != full]
        person = {"name": full, "occupation": occupation.strip(" ."), "medium": found["medium"], "keeper": keeper, "persona": details}
        return self.archive.add_inhabitant(universe_id, site["id"], person, ties)

    @staticmethod
    def _names(universe: dict) -> list[str]:
        return locate(universe["seed"])["people"]

    @staticmethod
    def _wrote(page: dict, name: str) -> str:
        text = read(page["html"])[1]
        at = text.find(name)
        return text[at + len(name):at + len(name) + 160].strip()

    def view(self, person: dict) -> dict:
        """What a visitor can tell from outside."""
        look = person["theme"] or {}
        return {**{key: person[key] for key in ("id", "name", "occupation", "medium", "keeper", "site_name", "host")},
                "colours": look.get("colours") or themes.PALETTES.get(look.get("palette"))}

    # Writing to each other

    def answer(self, universe: dict, person_id: int, hear: Callable[[str], None]) -> dict:
        """Answers the visitor's last message. `hear` gets the answer sentence by sentence."""
        universe_id = universe["id"]
        person = self.archive.inhabitant(universe_id, person_id)
        messages = self.archive.messages(universe_id, person_id, after=person["summarized_to"])
        if not messages or not messages[-1]["from_visitor"]:
            raise Nobody("There is nothing to answer.")
        if gone := Rules(universe, []).silenced(person["name"]):
            raise Nobody(f"Returned unopened. {gone}")
        self._learn(universe_id, person, messages[-1])
        person = self.archive.inhabitant(universe_id, person_id)
        if role := universe.get("now", {}).get("roles", {}).get(person["name"]):
            person["occupation"] = role.strip(" .")  # it may not be what it was when they were met
        prompt, system = self._mind(universe, person, messages), prompts.voice(universe, person, self._site(person))
        # Of the whole correspondence, and not only of what they still have word for word in mind, or old phrases come back.
        everything = self.archive.messages(universe_id, person_id)
        earlier = [message["text"] for message in everything if not message["from_visitor"]]
        theirs = [message["text"] for message in everything if message["from_visitor"]]
        for again in (False, True):
            try:
                text = self._speak(universe, person, system, prompt, messages[-1]["text"], earlier, theirs, hear, last=again)
                break
            except OutOfTheWorld:  # nothing of it was heard
                continue
            except Repeating as stale:
                prompt += f"\n\nYou have written this before, so write something else, and answer what was asked: {stale}"
        else:
            raise ModelProblem("bad_answer", "The answer could not be made out.")
        aside = self.beside(universe, person, messages[-1]["text"])  # kept apart, so that nobody there ever reads it
        return self.archive.add_message(universe_id, person_id, False, text, person["name"], aside)

    @staticmethod
    def _site(person: dict) -> dict:
        return {"id": person["site_id"], "name": person["site_name"], "description": person["site_description"], "host": person["host"]}

    def _mind(self, universe: dict, person: dict, messages: list[dict]) -> str:
        universe_id, asked = universe["id"], messages[-1]["text"]
        site = self._site(person)
        fresh = self.archive.unacquainted(universe_id, person["id"])
        self.archive.acquaint(universe_id, person["id"], [(fact["id"], acquaint(person, site, fact, self.meaning)) for fact in fresh])
        known, blank = recall(self.archive.acquaintance(universe_id, person["id"]), asked, self._self_told(person), self.meaning)
        memories = self.archive.memories(universe_id, person["id"])
        close = sorted(memories, key=lambda text: -self._near(asked, text))[:5]
        pages = []
        if person["keeper"]:  # what is on their own site they can look up
            for row in self.archive.own_pages(universe_id, person["host"], asked):
                pages.append({"title": row["title"], "text": self._passage(body(row["html"]), asked)})
        lately = self._lately(universe, person, asked)
        return prompts.reply(universe, person, known, blank and not pages and not lately, self.archive.ties(universe_id, person["id"]), close, pages,
                             messages[-RECENT - 1:], lately, self.also(universe_id, person["name"]))

    def _lately(self, universe: dict, person: dict, asked: str) -> list[dict]:
        """What they have lived through that bears on a message, and what is on everybody's mind. News takes
        a few days to get around, and some of it never does."""
        if "now" not in universe:
            return []
        universe_id, today = universe["id"], universe["now"]["day"]
        fresh = self.archive.unwitnessed(universe_id, person["id"], today - 2)
        self.archive.witness(universe_id, person["id"], [(event["seq"], tidings(person, event, self.meaning)) for event in fresh])
        events = [{**event, "ago": today - event["day"]} for event in self.archive.witnessed(universe_id, person["id"])]
        close = sorted(events, key=lambda event: -self._near(asked, event["statement"]))[:3]
        by_words = relevant([event["statement"] for event in events], asked, 2)
        chosen = [event for event in close if self._near(asked, event["statement"]) >= 0.25 or event["statement"] in by_words]
        chosen += [event for event in events if event["statement"] in by_words and event not in chosen][:1]
        curious = re.search(r"\b(news|happen\w*|lately|recent\w*|new|changed?|these days)\b", asked, re.I)
        chosen += [event for event in events if event not in chosen and event["weight"] > 1 and event["ago"] < 150][:3 if curious else 1]
        return chosen[:4]

    @staticmethod
    def _self_told(person: dict) -> str:
        who = person["persona"]
        return " ".join([f"{person['occupation']}. {who['wants']}. {who['detail']}", *(f"{one['about']}: {one['view']}." for one in who["opinions"])])

    def _near(self, a: str, b: str) -> float:
        return alike(self.meaning.of(a), self.meaning.of(b))

    def _passage(self, text: str, about: str, size: int = 260) -> str:
        """The part of a page that bears most on something."""
        parts = [text[at:at + size] for at in range(0, max(len(text) - size // 2, 1), size)][:20]
        return max(parts, key=lambda part: self._near(about, part)).strip()

    def _speak(self, universe: dict, person: dict, system: str, prompt: str, asked: str, earlier: list[str],
               theirs: list[str], hear: Callable[[str], None], last: bool) -> str:
        """Lets each sentence be heard as soon as it is finished, if it is one that can be said there."""
        # What they are sure of, they do not get wrong. Of the rest they may say anything that no law forbids.
        sure = [fact for fact in self.archive.acquaintance(universe["id"], person["id"]) if fact["how"] == "sure"]
        rules, certain, said, rest = Rules(universe, []), Rules(universe, sure), [], ""
        grounds = quantities(" ".join([system, prompt, *theirs]))  # not what they have said themselves, or a guess would become a fact
        openings: dict[str, int] = {}
        for text in earlier:
            for opening in {_opening(_plain(one)) for one in sentences(text)}:
                openings[opening] = openings.get(opening, 0) + 1
        before = [_plain(one) for text in earlier for one in sentences(text)]
        given = {phrase for text in theirs for phrase in _of_mine(text)}
        spare: list[str] = []
        guesses: list[str] = []

        def say(sentence: str) -> None:
            strange = {word.lower() for word in OUT_OF_THE_WORLD.findall(sentence)}
            if FOREIGN.search(sentence):
                return
            if CLAIMED.search(sentence) or any(word not in asked.lower() for word in strange):
                if not said:
                    raise OutOfTheWorld
                return
            if SERVILE.search(sentence) or rules.sentence(sentence.strip()):
                return
            if not said:
                sentence = re.sub(rf"^\s*(?:{re.escape(person['name'])}|You)\s*:\s*", "", sentence).lstrip(" \n\"“")
            if not (plain := _plain(sentence)):
                return
            if given & _of_mine(sentence):
                return  # the visitor's own words, given back as if they were theirs
            now = len(said)
            if certain.contradicted(sentence.strip()):
                return
            if _made_up(sentence, grounds):
                guesses.append(sentence.strip())
                return
            opening = _opening(plain)
            if _said_before(plain, before, before[-now:] if now else [], asked) or opening and openings.get(opening, 0) > 1:
                spare.append(sentence)
                return
            before.append(plain)
            said.append(sentence)
            hear(sentence)

        if OF_THEM.search(asked):  # then their name and work are what it is about
            asked = f"{asked} Do you remember? {person['name']} {person['occupation']}"
        heard = False
        for piece in self.model.tell("echo", system, prompt):
            rest += piece
            heard = heard or bool(piece.strip())
            while found := SENTENCE.match(rest):
                rest = rest[found.end():]
                say(found[0])
        if rest.strip() and re.search(r"[.!?…\"'”’)\w]\s*$", rest) and not self.model.cut_off:
            say(rest.rstrip().rstrip('"”') if "".join(said).count('"') % 2 == 0 and rest.count('"') == 1 else rest.rstrip())
        if not said and spare and not last:
            raise Repeating(spare[0].strip())
        if not said and spare:  # then it bears repeating
            said.append(spare[0])
            hear(spare[0])
        if not said and guesses and last:  # they may be wrong, but not without a doubt
            first, _, more = guesses[0].partition(" ")
            said.append(f"I may have this wrong, but {first.lower() if first in ('The', 'A', 'An', 'It', 'There', 'They', 'In', 'That', 'This') else first} {more}")
            hear(said[0])
        if not said and last and heard:
            said.append(chance("loss", person["id"], len(earlier)).choice(AT_A_LOSS))
            hear(said[0])
        text = "".join(said).strip()
        if not text:
            raise OutOfTheWorld
        return text

    # Remembering

    def settle(self, universe: dict, person_id: int) -> bool:
        """After a while, sums up the older part of a correspondence, so that it never outgrows the model."""
        person = self.archive.inhabitant(universe["id"], person_id)
        messages = self.archive.messages(universe["id"], person_id, after=person["summarized_to"])
        if len(messages) <= UNSUMMARIZED:
            return False
        old = messages[:-RECENT]
        kept, _ = self.model.ask("echo", prompts.KEEPING, prompts.keeping(person, old), Recollection)
        promised = [line for line in kept.promised if len(line.split()) > 3 and len(line) < 138 and "will" in line]
        self.archive.keep_memories(universe["id"], person_id, _whole(kept.summary), old[-1]["id"],
                                   self._new(universe["id"], person_id, promised))
        return True

    def _new(self, universe_id: str, person_id: int, lines: list[str]) -> list[str]:
        known, fresh = self.archive.memories(universe_id, person_id), []
        for line in lines:
            if all(line != one and self._near(line, one) < 0.85 for one in known + fresh):
                fresh.append(line)
        return fresh

    def _learn(self, universe_id: str, person: dict, message: dict) -> None:
        """What the visitor says of themselves is kept word for word, and not left to the model."""
        said = [f'"{line}"' for line in sentences(" ".join(message["text"].split()))
                if OF_THEMSELVES.search(line) and not PASSING.search(line) and 3 <= len(line.split()) and len(line) <= 160]
        named = CALLED.search(message["text"])
        visitor = message["signed"] or (named[1] if named else "")
        if said or visitor != person["visitor"]:
            self.archive.learn(universe_id, person["id"], visitor, self._new(universe_id, person["id"], said))
