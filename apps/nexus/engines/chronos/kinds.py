"""What can happen, and what comes of it. No model: each kind looks at the state, and either makes
an event out of what is really there or declines."""
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from engines.chronos.world import LEVELS, Dice, Setting, the, touches

ORDINANCES = ["Every complaint must be made in writing, standing up", "Queues form on the left", "Each household declares its spare chairs",
              "Names on doors must be legible from the street", "Keys found in public are kept for a year and a day",
              "Borrowed ladders are returned by sundown", "Shop signs may not contain riddles", "Umbrellas are to be labelled",
              "Every bench carries the name of whoever repairs it", "Receipts are kept for nine years",
              "Whistling indoors needs the consent of those present", "Parcels are opened in front of a witness",
              "Notices are taken down by those who put them up", "Stairs are swept from the top"]
HOLIDAYS = [f"{form} of {what}" for form in ("Week", "Evening", "Day", "Festival", "Procession", "Supper", "Fair", "Morning") for what in (
    "Small Repairs", "Returned Books", "Apologies", "the Second Kettle", "Lost Gloves", "Unfinished Work", "Old Coats", "Strangers", "Paper Boats",
    "the Long Table", "Borrowed Chairs", "Recipes", "Aunts", "Good Excuses")]
FASHIONS = ["buttons that do not match", "hats worn indoors", "handwritten calling cards", "very long scarves", "furniture painted grey",
            "soup for breakfast", "gloves in two colours", "naming one's bicycle", "secondhand spectacles", "folding maps as gifts",
            "coats with a stranger's initials", "keeping a single hen", "letters sealed with thread", "chairs without backs"]
WORKS = [f"{form} about {what}" for form in ("a song", "a play", "a novel", "a mural", "a poem", "an opera", "a dance", "a catalogue") for what in (
    "a borrowed ladder", "somebody's aunt", "doorknobs", "a tax inspector", "places to sit", "sighs", "a staircase", "bad knees",
    "a parcel nobody collected", "two neighbours", "the wrong hat", "an unpaid bill")]
DEVICES = [f"{thing} that {what}" for thing in ("a lock", "a scale", "a filing cabinet", "a door", "a pen", "a cart", "a stamp", "a stove", "a ladder",
                                                 "a typewriter", "a shelf", "a pump", "a counter") for what in (
    "records who used it last", "repairs itself", "dates everything", "cannot be borrowed", "makes no sound", "takes two people to use",
    "folds into a case", "recognises regular customers", "reports what is missing", "needs attention once a week")]
LESSONS = ["bookkeeping", "polite refusal", "map reading", "the repair of hinges", "handwriting", "soup", "arithmetic for shopkeepers", "public speaking",
           "darning", "the reading of old labels", "folding", "how to complain", "indoor gardening"]
QUARRELS = ["the use of a shared corridor", "who had signed first", "a missing ledger", "the order of names on a plaque", "an unreturned key",
            "the thickness of a wall", "whose turn it was", "a portrait and where to hang it", "a remark at a dinner", "three metres of fence"]

# What was added later. Only universes that began after that have it, as the others follow from what there was then.
MORE = {id(old): old + new for old, new in (
    (ORDINANCES, ["Doors are held for whoever is carrying more", "Clocks in public view must agree with each other", "Every shop keeps one chair for the tired",
                  "Lost gloves are hung at shoulder height", "Bells may be answered but not returned", "Letters to officials are limited to one grievance", "Cellars are aired on the first of the month",
                  "Dogs give way to prams", "Unclaimed coats belong to the coldest person present", "Whoever breaks a silence must have a reason"]),
    (HOLIDAYS, [f"{form} of {what}" for form in ("Night", "Hour", "Regatta", "Parade", "Vigil", "Picnic") for what in (
        "Odd Socks", "Forgotten Names", "the Good Table", "Late Letters", "Mended Chairs", "Slow Walking", "Neighbours", "Quiet Uncles", "Spare Keys", "Second Helpings")]),
    (FASHIONS, ["collars turned up in all weathers", "carrying an empty birdcage", "tea without the tea", "waistcoats worn back to front", "whispered greetings", "very small handbags", "ribbons on ladders",
                "having one's portrait drawn from behind", "keeping the curtains shut at noon", "borrowed surnames", "shoes of slightly different sizes"]),
    (WORKS, [f"{form} about {what}" for form in ("a ballad", "a puppet show", "a tapestry", "a long letter", "a recital", "a frieze") for what in (
        "a lift that stopped", "the last biscuit", "waiting rooms", "a cousin's garden", "an overdue book", "two left shoes", "a draught", "the wrong funeral", "a very old cake")]),
    (DEVICES, [f"{thing} that {what}" for thing in ("a kettle", "a letterbox", "a turnstile", "a lamp", "a bench", "a wheelbarrow", "a signpost", "a mop") for what in (
        "apologises", "keeps its own accounts", "only works for the left-handed", "remembers the weather", "can be argued with", "is never quite level", "counts whoever passes", "refuses on principle")]),
    (LESSONS, ["knots", "the keeping of diaries", "reading aloud", "sharpening", "queueing", "letter writing for the impatient", "mending umbrellas", "the names of clouds", "how to leave a party"]),
    (QUARRELS, ["who may ring first", "a borrowed carpet", "the spelling of a name", "an anniversary both had claimed", "a window that would not shut", "the last chair", "a joke in the minutes"]))}


AGES = 5000  # days after which something may come round again


@dataclass
class Moment:
    """Somewhere in time, with something about to happen. `path` says where it came from, and is what chance goes by."""

    place: Setting
    state: dict
    day: int
    dice: Dice
    path: str
    cause: int | None = None
    data: dict = field(default_factory=dict)

    def roll(self, sides: int, what: str) -> int:
        return self.dice.roll(sides, self.path, what)

    def between(self, low: int, high: int, what: str) -> int:
        return self.dice.between(low, high, self.path, what)

    def pick(self, items: list, what: str):
        return self.dice.pick(items, self.path, what)

    def body(self, what: str = "body", other: str = "") -> str | None:
        """An institution. Those in trouble are in the news more."""
        names = [name for name in self.place.institutions if name != other]
        return self.pick([name for name in names for _ in range(1 + (self.state["standing"][name] < 350))], what)

    def fresh(self, pool: list[str], what: str) -> str | None:
        """Something not seen here for a long time, that has nothing to do with any law."""
        used, pool = self.state["used"], self.all_of(pool)
        return self.pick([item for item in pool if self.day - used.get(item, -AGES) >= AGES and not touches(item, self.place.laws)], what)

    def all_of(self, pool: list[str]) -> list[str]:
        return MORE[id(pool)] if self.state.get("edition", 1) > 1 else pool

    def out(self) -> set[str]:
        return {*self.state["dead"], *self.place.silent}

    def newcomer(self, what: str) -> str | None:
        busy = {*self.state["posts"].values(), *self.out()}
        return self.pick([name for name in self.place.names if name not in busy and f"left {name}" not in self.state["used"]], what)

    def crowd(self) -> str:
        return self.pick(self.place.groups, "crowd") or f"People in {self.place.capital}"


@dataclass
class Draft:
    weight: int
    headline: str
    statement: str
    about: list[str]
    effects: list[list]
    # (kind, least days, most days, chance in 100, data)
    follows: list[tuple] = field(default_factory=list)


def _capital(text: str) -> str:
    return text[0].upper() + text[1:]


# Economy

def some(thing: str) -> str:
    """The way a thing is written about: "a loaf of bread", "coffee", "Port Hesper rent"."""
    plain = thing if re.search(r"\s[A-Z]", thing) else thing[0].lower() + thing[1:]
    return f"{'an' if plain[0] in 'aeiou' else 'a'} {plain}" if " of " in plain and not re.match(r"(an?|the)\b", plain) else plain


def shortage(m: Moment) -> Draft | None:
    goods = sorted(thing for thing in m.state["prices"] if m.place.prices[thing]["attribute"] == "price")  # rent does not run out
    thing = m.data.get("thing") or m.pick(goods, "thing")
    if not thing:
        return None
    return Draft(2, f"Shortage: {thing}", f"Deliveries fell behind, and {some(thing)} became hard to find in {m.place.capital}.",
                 [thing, m.place.capital], [["level", "prosperity", -45], ["level", "trust", -15]],
                 [("dearer", 8, 40, 90, {"thing": thing}), ("protest", 25, 90, 30, {"over": f"the shortage of {thing if ' of ' not in thing else thing.split(' of ', 1)[1]}"})])


def dearer(m: Moment, up: bool = True) -> Draft | None:
    thing = m.data.get("thing") or m.pick(sorted(m.state["prices"]), "thing")
    if not thing:
        return None
    old, first = m.state["prices"][thing], m.place.prices[thing]
    step = max(1, old * m.between(10, 28, "step") // 100)
    new = old + step if up else old - step
    if new < max(1, first["value"] // 3) or new > first["value"] * 6:  # nothing is given away, and nobody could pay that
        return None
    sign = first["sign"]
    return Draft(1, f"{_capital(thing)}: {sign}{old} becomes {sign}{new}",
                 f"The price of {some(thing)} {'rose' if up else 'fell'} from {sign}{old} to {sign}{new}.", [thing],
                 [["price", thing, new], ["level", "trust", -12 if up else 10]],
                 [("protest", 10, 60, 18, {"over": f"the price of {some(thing)}"})] if up else [])


def cheaper(m: Moment) -> Draft | None:
    return dearer(m, up=False)


def good_year(m: Moment) -> Draft | None:
    body = m.body()
    return body and Draft(2, f"{body} reports its best year", f"{_capital(the(body))} reported the best year it has on record.", [body],
                          [["standing", body, 70], ["level", "prosperity", 40]],
                          [("holiday", 30, 120, 30, {"by": body}), ("inquiry", 120, 400, 20, {"body": body, "into": "where the money went"})])


def unpaid(m: Moment) -> Draft | None:
    body = m.body()
    if not body or m.state["levels"]["prosperity"] > 620:
        return None
    return Draft(2, f"{body} cannot pay its staff", f"{_capital(the(body))} could not pay its staff on time.", [body],
                 [["standing", body, -90], ["level", "prosperity", -20], ["level", "trust", -25]],
                 [("inquiry", 15, 60, 60, {"body": body, "into": "the missing wages"}), ("protest", 5, 30, 35, {"over": "unpaid wages", "body": body})])


# Politics

def inquiry(m: Moment) -> Draft | None:
    body = m.data.get("body") or m.body()
    by = body and m.body("by", other=body)
    if not body or not by:
        return None
    into = m.data.get("into") or "how it keeps its records"
    return Draft(1, f"Inquiry into {body}", f"{_capital(the(by))} opened an inquiry into {the(body)}, about {into}.", [body, by],
                 [["standing", body, -25]], [("verdict", 50, 170, 100, {"body": body, "by": by})])


def verdict(m: Moment) -> Draft | None:
    if not m.cause:
        return None
    body, by = m.data["body"], m.data["by"]
    if m.roll(1000, "guilt") < m.state["standing"][body]:
        return Draft(1, f"{body} is cleared", f"The inquiry by {the(by)} found nothing wrong at {the(body)}.", [body, by],
                     [["standing", body, 60], ["level", "trust", 15]])
    return Draft(2, f"{body} is found at fault", f"The inquiry by {the(by)} found {the(body)} at fault.", [body, by],
                 [["standing", body, -80], ["level", "trust", -30], ["level", "order", -15]], [("departure", 3, 25, 85, {"of": body})])


def _posts(m: Moment, of: str | None = None) -> list[str]:
    return sorted(title for title, holder in m.state["posts"].items()
                  if holder and holder not in m.out() and (of is None or title.endswith(the(of)) or m.place.posts.get(title, {}).get("of") == of))


def departure(m: Moment) -> Draft | None:
    of = m.data.get("of")
    title = m.pick(_posts(m, of), "post")
    if not title and of:  # nobody has heard of its head until now, when they are gone
        return Draft(1, f"Changes at {of}", f"The head of {the(of)} left without a statement.", [of], [["standing", of, -15]],
                     [("appointment", 5, 40, 100, {"title": f"Head of {the(of)}", "of": of})])
    if not title:
        return None
    who = m.state["posts"][title]
    return Draft(3, f"{who} steps down", f"{who} stepped down as {title}.", [who, title], [["post", title, None], ["used", f"left {who}"], ["level", "order", -30]],
                 [("appointment", 5, 45, 100, {"title": title, "of": of or m.place.posts.get(title, {}).get("of", "")})])


def appointment(m: Moment) -> Draft | None:
    title = m.data.get("title")
    if not title:  # an institution whose head nobody has heard of yet
        of = m.pick([name for name in m.place.institutions if not _posts(m, name)], "of")
        title = of and f"Head of {the(of)}"
    else:
        of = m.data["of"]
    if not title or m.state["posts"].get(title):
        return None
    who = m.newcomer("who")
    return who and Draft(2, f"{who} becomes {title}", f"{who} became {title}.", [who, title, *([of] if of else [])],
                         [["post", title, who], ["level", "order", 20], *([["standing", of, 25]] if of in m.state["standing"] else [])])


def death(m: Moment) -> Draft | None:
    title = m.pick(_posts(m), "post")
    if not title or len(m.out()) > 4 + m.day // 1500:  # a place this small would notice
        return None
    who = m.state["posts"][title]
    return Draft(3, f"{who} has died", f"{who}, {title}, died after a short illness.", [who, title],
                 [["dead", who], ["post", title, None], ["level", "order", -25], ["level", "trust", 10]],
                 [("appointment", 10, 50, 100, {"title": title, "of": m.place.posts.get(title, {}).get("of", "")}),
                  ("remembrance", 300, 420, 70, {"who": who})])


def ordinance(m: Moment) -> Draft | None:
    rule, by = m.fresh(ORDINANCES, "rule"), m.body()
    if not rule or not by or len(m.state["rules"]) > 5:
        return None
    return Draft(2, f"New rule: {rule[0].lower()}{rule[1:]}", f"{_capital(the(by))} made a new rule: {rule[0].lower()}{rule[1:]}.", [by, rule],
                 [["rule", rule, by], ["used", rule], ["level", "order", 25], ["level", "trust", -15]],
                 [("protest", 10, 80, 35, {"over": "the new rule", "rule": rule, "body": by}), ("repeal", 400, 1500, 55, {"rule": rule})])


def repeal(m: Moment) -> Draft | None:
    rule = m.data.get("rule")
    if rule not in m.state["rules"]:
        return None
    by = m.state["rules"][rule]["by"]
    return Draft(1, "A rule is withdrawn", f"{_capital(the(by))} withdrew its rule: {rule[0].lower()}{rule[1:]}.", [by, rule],
                 [["repeal", rule], ["level", "trust", 25]])


def protest(m: Moment) -> Draft | None:
    if not m.cause or m.data.get("rule") and m.data["rule"] not in m.state["rules"]:
        return None
    body = m.data.get("body") or m.body()
    if not body:
        return None
    days = m.between(2, 19, "days")
    return Draft(2, f"Protest at {body}", f"{m.crowd()} gathered outside {the(body)} for {days} days over {m.data['over']}.", [body],
                 [["level", "order", -50], ["standing", body, -30], ["level", "trust", -10]],
                 [("repeal", 10, 60, 60, {"rule": m.data["rule"]})] if m.data.get("rule") else
                 [("concession", 8, 40, 45, {"body": body, "over": m.data["over"]})])


def concession(m: Moment) -> Draft | None:
    body = m.data.get("body")
    return Draft(1, f"{body} gives way", f"{_capital(the(body))} promised relief over {m.data['over']}.", [body],
                 [["level", "order", 30], ["level", "trust", 25], ["standing", body, 15]]) if m.cause else None


# Culture

def holiday(m: Moment) -> Draft | None:
    name, by = m.fresh(HOLIDAYS, "name"), m.data.get("by") or m.body()
    return name and by and Draft(2, f"First {name}", f"{m.place.capital} held its first {name}, paid for by {the(by)}.", [name, by, m.place.capital],
                                 [["used", name], ["level", "trust", 35], ["standing", by, 20],
                                  ["fact", name, "first held", None, f"The {name} has been held in {m.place.capital} since {{year}}."]])


def fashion(m: Moment) -> Draft | None:
    what = m.fresh(FASHIONS, "what")
    return what and Draft(1, f"In fashion: {what}", f"{m.crowd()} took up {what}, and others copied it.", [what],
                          [["used", what], ["level", "trust", 8]], [("backlash", 60, 300, 40, {"what": what})])


def backlash(m: Moment) -> Draft | None:
    return Draft(1, f"Enough of {m.data['what']}", f"Letters to the editor called for an end to {m.data['what']}.", [m.data["what"]],
                 [["level", "trust", -8]]) if m.cause else None


def work(m: Moment) -> Draft | None:
    what, who = m.fresh(WORKS, "what"), m.newcomer("who")
    return what and who and Draft(2, f"{who} presents {what}", f"{who} presented {what} in {m.place.capital}, to mixed opinions.", [who, what],
                                  [["used", what], ["level", "learning", 15],
                                   ["fact", who, "known for", what, f"{who} is known for {what}."]])


def quarrel(m: Moment) -> Draft | None:
    a = m.body()
    b, over = a and m.body("other", other=a), m.pick([one for one in m.all_of(QUARRELS) if not touches(one, m.place.laws)], "over")
    return a and b and over and Draft(1, f"{a} and {b} fall out", f"{_capital(the(a))} and {the(b)} fell out over {over}.", [a, b],
                                      [["level", "order", -12], ["standing", a, -8], ["standing", b, -8]],
                                      [("settlement", 60, 500, 65, {"a": a, "b": b, "over": over})])


def settlement(m: Moment) -> Draft | None:
    a, b = m.data.get("a"), m.data.get("b")
    return Draft(1, f"{a} and {b} settle", f"{_capital(the(a))} and {the(b)} settled their quarrel over {m.data['over']}.", [a, b],
                 [["level", "order", 14], ["level", "trust", 12]]) if m.cause else None


def remembrance(m: Moment) -> Draft | None:
    who = m.data.get("who")
    return Draft(1, f"A year without {who}", f"{m.place.capital} marked a year since the death of {who}.", [who],
                 [["level", "trust", 18]]) if m.cause and who in m.state["dead"] else None


# Technology

def device(m: Moment) -> Draft | None:
    what, by = m.fresh(DEVICES, "what"), m.body()
    return what and by and Draft(2, f"{by} shows {what}", f"{_capital(the(by))} put {what} into service.", [by, what],
                                 [["used", what], ["level", "learning", 32], ["standing", by, 30],
                                  ["fact", what, "in service since", None, f"{_capital(what)} has been in service at {the(by)} since {{year}}."]],
                                 [("spread", 90, 420, 60, {"what": what}), ("accident", 20, 260, 30, {"what": what, "by": by})])


def spread(m: Moment) -> Draft | None:
    what = m.data.get("what")
    return Draft(1, f"Everybody wants {what}", f"{_capital(what)} could now be found all over {m.place.capital}.", [what, m.place.capital],
                 [["level", "learning", 10], ["level", "prosperity", 20]]) if m.cause else None


def accident(m: Moment) -> Draft | None:
    what, by = m.data.get("what"), m.data.get("by")
    return Draft(2, f"Accident at {by}", f"{_capital(what)} failed at {the(by)}, and {m.between(2, 14, 'hurt')} people were hurt.", [by, what],
                 [["level", "learning", -20], ["standing", by, -50], ["level", "trust", -15]],
                 [("inquiry", 4, 30, 80, {"body": by, "into": "the accident"})]) if m.cause else None


def lesson(m: Moment) -> Draft | None:
    what, by = m.fresh(LESSONS, "what"), m.body()
    return what and by and Draft(1, f"Evening classes in {what}", f"{_capital(the(by))} began evening classes in {what}.", [by, what],
                                 [["used", what], ["level", "learning", 18], ["level", "trust", 8]])


def discovery(m: Moment) -> Draft | None:
    by = m.body()
    if not by or m.state["levels"]["learning"] < 400:
        return None
    age = m.between(60, 400, "age")
    return Draft(1, f"Old papers at {by}", f"Papers {age} years old were found behind a wall at {the(by)}.", [by],
                 [["level", "learning", 25]], [("quarrel", 20, 120, 35, {})])


# The land

def lean(m: Moment) -> Draft | None:
    return Draft(2, "A lean stretch", f"It was the leanest stretch {m.place.name} had seen in {m.between(4, 30, 'years')} years.", [m.place.name],
                 [["level", "land", -90], ["level", "prosperity", -30], ["people", -4]],
                 [("shortage", 15, 80, 65, {}), ("recovery", 150, 420, 90, {})])


def plenty(m: Moment) -> Draft | None:
    return Draft(1, "Plenty for once", f"There was more than enough of everything in {m.place.name}, and the stores were full.", [m.place.name],
                 [["level", "land", 55], ["level", "prosperity", 30], ["people", 5]], [("cheaper", 10, 60, 70, {})])


def recovery(m: Moment) -> Draft | None:
    return Draft(1, "The worst is over", f"{m.place.name} recovered from the lean stretch.", [m.place.name],
                 [["level", "land", 80], ["level", "trust", 15]]) if m.cause else None


def collapse(m: Moment) -> Draft | None:
    body = m.body()
    return body and Draft(2, f"Part of {body} collapses", f"The ground gave way under {the(body)}, and part of the building came down.", [body],
                          [["level", "land", -35], ["standing", body, -20]],
                          [("rebuilding", 90, 400, 85, {"body": body}), ("inquiry", 10, 50, 30, {"body": body, "into": "the state of its cellars"})])


def rebuilding(m: Moment) -> Draft | None:
    body = m.data.get("body")
    return Draft(1, f"{body} is rebuilt", f"{_capital(the(body))} moved back into its repaired building.", [body],
                 [["standing", body, 35], ["level", "prosperity", 12]]) if m.cause else None


# Added with the second edition

def merger(m: Moment) -> Draft | None:
    a = m.body()
    b = a and m.body("other", other=a)
    return a and b and Draft(2, f"{a} and {b} share a roof", f"To save on heating, {the(a)} and {the(b)} moved into one building.", [a, b],
                             [["standing", a, 10], ["standing", b, -15], ["level", "prosperity", 18]], [("quarrel", 40, 300, 55, {})])


def windfall(m: Moment) -> Draft | None:
    body = m.body()
    return body and Draft(2, f"An unexpected legacy for {body}", f"A stranger left everything they had to {the(body)}, with a list of conditions.", [body],
                          [["standing", body, 45], ["level", "prosperity", 22]], [("inquiry", 60, 240, 35, {"body": body, "into": "the conditions of a legacy"})])


def census(m: Moment) -> Draft | None:
    by, more = m.body(), m.between(1, 9, "more")
    return by and Draft(1, "Everybody is counted", f"{_capital(the(by))} counted everybody in {m.place.capital} twice, and got {more} more the second time.", [by, m.place.capital],
                        [["level", "learning", 12], ["level", "trust", -6]], [("protest", 15, 70, 15, {"over": "being counted"})])


def amnesty(m: Moment) -> Draft | None:
    by = m.body()
    return by and Draft(1, "All is forgiven", f"{_capital(the(by))} forgave every fine that was older than {m.between(3, 20, 'years')} years.", [by],
                        [["level", "trust", 30], ["level", "order", -10], ["standing", by, 25]])


def visitor(m: Moment) -> Draft | None:
    crowd, by = m.crowd(), m.body()
    return by and Draft(1, f"A delegation at {by}", f"{crowd} sent a delegation to {the(by)}. It was given tea, and nothing was signed.", [by],
                        [["level", "trust", 9], ["standing", by, 6]])


def club(m: Moment) -> Draft | None:
    what = m.fresh(LESSONS, "what")
    return what and Draft(1, f"A society for {what}", f"{m.crowd()} founded a society for {what}, and quarrelled over its name.", [what],
                          [["used", what], ["level", "learning", 9], ["level", "trust", 6]])


def outage(m: Moment) -> Draft | None:
    hours = m.between(2, 30, "hours")
    return Draft(2, f"{hours} hours without a connection", f"Nobody in {m.place.capital} could reach anybody for {hours} hours. Several people reported enjoying it.", [m.place.capital],
                 [["level", "order", -18], ["level", "learning", -8], ["level", "trust", 6]], [("inquiry", 5, 40, 45, {"into": "the silence"}), ("device", 40, 200, 40, {})])


def restoration(m: Moment) -> Draft | None:
    body = m.body()
    return body and Draft(1, f"Old instrument mended at {body}", f"{_capital(the(body))} got an instrument to work that nobody had understood for {m.between(30, 200, 'years')} years. It is still not clear what it measures.",
                          [body], [["level", "learning", 22], ["standing", body, 15]])


def tremor(m: Moment) -> Draft | None:
    return Draft(1, "The ground moved", f"The ground moved under {m.place.capital} for {m.between(3, 40, 'seconds')} seconds. Every picture had to be straightened.", [m.place.capital],
                 [["level", "land", -12], ["level", "trust", -6]], [("collapse", 1, 30, 25, {})])


def bloom(m: Moment) -> Draft | None:
    return Draft(1, "Something is growing", f"A plant nobody could name came up all over {m.place.name}, and was gone within {m.between(2, 6, 'weeks')} weeks.", [m.place.name],
                 [["level", "land", 25], ["level", "learning", 8]])


# How often each is considered. Those that only follow from something else are not here.
CHANCES: dict[str, dict[Callable, Callable[[dict], int]]] = {
    "economy": {shortage: lambda v: 2 + (v["land"] < 420) * 4, dearer: lambda v: 5 + (v["prosperity"] < 450) * 3,
                cheaper: lambda v: 3 + (v["prosperity"] > 550) * 3, good_year: lambda v: 1 + v["prosperity"] // 200,
                unpaid: lambda v: 1 + (v["prosperity"] < 430) * 4},
    "politics": {ordinance: lambda v: 5, appointment: lambda v: 3, inquiry: lambda v: 2 + (v["trust"] < 430) * 3,
                 departure: lambda v: 1 + (v["order"] < 420) * 2, death: lambda v: 1},
    "culture": {holiday: lambda v: 2 + (v["trust"] > 520) * 2, fashion: lambda v: 4, work: lambda v: 3, quarrel: lambda v: 3 + (v["trust"] < 430) * 3},
    "technology": {device: lambda v: 3, lesson: lambda v: 3 + (v["learning"] < 450) * 2, discovery: lambda v: 2},
    "environment": {lean: lambda v: 2 + (v["land"] < 450) * 2, plenty: lambda v: 2 + (v["land"] > 530) * 2, collapse: lambda v: 1},
}
LATER: dict[str, dict[Callable, Callable[[dict], int]]] = {
    "economy": {merger: lambda v: 1 + (v["prosperity"] < 470), windfall: lambda v: 2},
    "politics": {census: lambda v: 2, amnesty: lambda v: 1 + (v["trust"] < 450) * 2, visitor: lambda v: 2},
    "culture": {club: lambda v: 3},
    "technology": {outage: lambda v: 2, restoration: lambda v: 2},
    "environment": {tremor: lambda v: 2, bloom: lambda v: 2 + (v["land"] > 500)},
}
SECOND = {domain: {**kinds, **LATER[domain]} for domain, kinds in CHANCES.items()}


def chances(state: dict) -> dict[str, dict[Callable, Callable[[dict], int]]]:
    """What can happen in a universe: whatever there was when it began."""
    return SECOND if state.get("edition", 1) > 1 else CHANCES


KINDS = {kind.__name__: (domain, kind) for domain, kinds in (
    ("economy", (shortage, dearer, cheaper, good_year, unpaid)),
    ("politics", (inquiry, verdict, departure, appointment, death, ordinance, repeal, protest, concession)),
    ("culture", (holiday, fashion, backlash, work, quarrel, settlement, remembrance)),
    ("technology", (device, spread, accident, lesson, discovery)),
    ("environment", (lean, plenty, recovery, collapse, rebuilding))) for kind in kinds}
KINDS_LATER = {kind.__name__: (domain, kind) for domain, kinds in LATER.items() for kind in kinds}
# Days before the same kind of thing can happen to the same subject again.
REST = {"device": 150, "lesson": 200, "death": 900, "good_year": 700, "discovery": 1500, "lean": 700, "plenty": 400, "collapse": 2500, "shortage": 200, "dearer": 45, "cheaper": 45,
        "inquiry": 250, "unpaid": 500, "departure": 200, "quarrel": 300, "protest": 60, "merger": 2000, "windfall": 1500, "census": 1800, "amnesty": 1500, "visitor": 400, "outage": 700, "restoration": 1200, "tremor": 700, "bloom": 900}


def quarter(m: Moment) -> Draft:
    """Every 91 days things drift back towards ordinary, and pull each other along."""
    levels, effects = m.state["levels"], []
    pull = {"prosperity": (levels["land"] - 500) // 12 + (levels["order"] - 500) // 16, "order": (levels["trust"] - 500) // 12,
            "trust": (levels["prosperity"] - 500) // 12, "learning": (levels["prosperity"] - 500) // 16, "land": 0}
    for level in LEVELS:
        by = (500 - levels[level]) // 6 + pull[level] + m.between(-22, 22, level)
        effects.append(["level", level, by])
    for name, standing in sorted(m.state["standing"].items()):
        effects.append(["standing", name, (500 - standing) // 10 + m.between(-15, 15, name)])
    effects.append(["people", (levels["prosperity"] + levels["land"] - 1000) // 110 + m.between(-1, 2, "people")])
    return Draft(0, "Accounts", "A quarter was closed.", [], effects)
