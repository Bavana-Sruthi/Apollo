"""The part of CANON that needs no judgement.

Every claim comes out as one of:
  conflict  it cannot be true, and here is the law or fact that says so
  known     canon already says this
  clear     nothing in canon has anything to say about it
  unsure    it touches canon in a way that takes judgement, so a model is asked
"""
import re
from dataclasses import dataclass
from functools import lru_cache

import yaml

from engines.canon.recall import meanings, stems
from models.drafts import Claim
from services.settings import ROOT

PAST = re.compile(r"\b(was|were|opened|founded|established|created|built|born|died|closed|held|began|won|ended|since)\b", re.I)
NUMBER_WORDS = {word: n for n, word in enumerate(
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen "
    "seventeen eighteen nineteen twenty".split())}
UNITS = [
    ("money", r"[đƒ¤§þðƶŧħ₮₦₲₴◊ωλμ₡₪₭₵δøξ]\s?(\d+(?:\.\d+)?)"),  # signs, in lower case
    ("percent", r"(\d+(?:\.\d+)?)\s?(?:%|percent)"),
    ("clock", r"\b(\d\d:\d\d)\b"),
    ("degrees", r"(\d+(?:\.\d+)?) degrees"),
    ("interval", r"every (\d+(?:\.\d+)?) years"),
    ("nights", r"(\d+(?:\.\d+)?) nights"),
    ("people", r"(\d+(?:\.\d+)?)(?: \w+)? (?:people|residents|inhabitants)"),
    ("year", r"\b(1[89]\d\d|2[0-3]\d\d)\b"),
]


@dataclass
class Finding:
    kind: str
    reason: str = ""


TENS = {word: 10 * n for n, word in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
SCALES = {"hundred": 100, "thousand": 1000, "million": 1_000_000}
_SMALL = "|".join([*TENS, *NUMBER_WORDS])
WRITTEN = re.compile(rf"\b(?:(?:{_SMALL}|a(?= (?:hundred|thousand|million)))\b(?:[ -](?:and )?(?:{_SMALL}|hundred|thousand|million)\b)*)")
SPAN = {"decade": 10, "century": 100, "centuries": 100, "decades": 10, "year": 1, "years": 1}
ROUGHLY = re.compile(r"\b(over|about|around|nearly|almost|some|roughly|more than|less than|at least|or so|under|up to)\b")


LIVING = re.compile(r"\b(residents|inhabitants|population|people live|home to)\b", re.I)


def figures(text: str) -> str:
    """Lower case, with numbers that are written out as figures: "four hundred and twelve thousand" is 412000."""
    def worth(match: re.Match) -> str:
        total = part = 0
        last = None
        for word in re.findall(r"[a-z]+", match[0]):
            if word in SCALES:
                part = max(part, 1) * SCALES[word]
                if SCALES[word] > 100:
                    total, part = total + part, 0
            elif word not in ("and", "a"):
                value = TENS.get(word, NUMBER_WORDS.get(word, 0))
                if last is not None and not (last in TENS and value < 10) and last not in SCALES:
                    return match[0]  # "one two": not one number
                part += value
            last = word if word not in ("and", "a") else last
        return str(total + part)

    text = re.sub(r"(?<=\d),(?=\d{3})", "", text.lower())
    text = WRITTEN.sub(worth, text)
    return re.sub(r"(\d+(?:\.\d+)?) (hundred|thousand|million)\b", lambda m: str(round(float(m[1]) * SCALES[m[2]])), text)


def quantities(text: str, now: int | None = None, money: frozenset = frozenset()) -> dict[str, list[str]]:
    """The amounts in a text, by what they are amounts of. With `now`, the current year, "eighty years ago" is a year as well, and
    with the names of its `money`, "forty drowses" is a price."""
    text = figures(text)
    if money:
        text = re.sub(rf"\b(\d+(?:\.\d+)?) (?:{'|'.join(map(re.escape, sorted(money)))})\b", r"đ\1", text)
    text = re.sub(r"\b(\d{1,2})(?::(\d\d))? ?([ap])\.?m\b", lambda m: f"{int(m[1]) % 12 + 12 * (m[3] == 'p'):02}:{m[2] or '00'}" if int(m[1]) <= 12 else m[0], text)
    if now and not ROUGHLY.search(text):
        for pattern in (r"\b(\d+|half a|a) (years?|decades?|century|centuries) ago\b", r"\bbeen\b[^.;]{0,40}? for (\d+|half a|a) (years?|decades?|century|centuries)\b"):
            text = re.sub(pattern, lambda m: f"{m[0]} since {now - int(SPAN[m[2]] * (int(m[1]) if m[1].isdigit() else 0.5 if m[1] == 'half a' else 1))}", text)
        text = re.sub(r"\blast year\b", f"last year in {now - 1}", text)
    found = {}
    for unit, pattern in UNITS:
        values = [value.rstrip(".") for value in re.findall(pattern, text)]
        if values:
            found[unit] = [value if ":" in value else str(float(value)).removesuffix(".0") for value in values]
            text = re.sub(pattern, " ", text)
    return found


def checks(universe: dict) -> dict:
    """From the file beside an authored universe, or from what GENESIS wrote into a found one."""
    known, now = _authored(universe["id"]) or universe["genesis"].get("checks", {}), universe.get("now")
    if not now:
        return known
    # Time has passed: prices may be others, and some people are gone.
    return {**known, "always": now.get("always", known.get("always", [])), "conditions": [*known.get("conditions", []), *now.get("conditions", [])]}


@lru_cache
def _authored(universe_id: str) -> dict:
    path = ROOT / "universes" / "canon" / f"{universe_id}.yaml"
    return yaml.safe_load(path.read_text(encoding="utf-8")) if path.exists() else {}


class Rules:
    def __init__(self, universe: dict, facts: list[dict]):
        self.year = universe["year"]
        known = checks(universe)
        self.impossible = [(re.compile(c["when"], re.I), re.compile(c["unless"], re.I), c["law"])
                           for c in known.get("impossible", [])]
        self.conditions = [(c, re.compile(c["cannot"], re.I), re.compile(c["unless"], re.I))
                           for c in known.get("conditions", [])]
        self.names = {self._bare(other): self._bare(name)
                      for name, others in known.get("aliases", {}).items() for other in others}
        self.money = frozenset(form for name in [*known.get("money", []), *(fact["value"] for fact in facts if fact["attribute"].lower() == "money")]
                               for form in (name.lower(), name.lower().removesuffix("s")) if re.fullmatch(r"[^\W\d_][\w' -]{2,40}", form))
        self.facts = [(fact, self._name(fact["subject"]), quantities(fact["statement"], None, self.money),
                       meanings(f"{fact['attribute']} {fact['statement']}") - meanings(fact["subject"]))
                      for fact in facts]
        self.subjects = [stems(name) for name in {subject for _, subject, _, _ in self.facts}]

    @staticmethod
    def _bare(name: str) -> str:
        return " ".join(re.sub(r"^(the|a|an|dr\.?) ", "", name.lower().strip()).split())

    def _name(self, name: str) -> str:
        bare = self._bare(name)
        return self.names.get(bare, bare)

    def sentence(self, text: str) -> str | None:
        """The law a sentence breaks whatever else is true, if any."""
        text = re.sub(r"n['’]t\b", " not", text)
        for when, unless, law in self.impossible:
            if when.search(text) and not unless.search(text):
                return law
        years = [int(year) for year in quantities(text).get("year", [])]
        for condition, cannot, unless in self.conditions:
            who = condition["who"]
            # Only a sentence that starts with them is about something they do.
            if re.match(rf"\W*((dr|doctor|governor)\.? )?({re.escape(who)}|{re.escape(who.split()[-1])})\b(?!')", text, re.I):
                then = not years or max(years) > condition["since"]
                if then and cannot.search(text) and not unless.search(text):
                    return condition["law"]
        return None

    def silenced(self, name: str) -> str | None:
        """Why this person cannot be saying anything today, if they cannot."""
        for condition, _, _ in self.conditions:
            if self._name(name) == self._bare(condition["who"]):
                return condition["law"]
        return None

    def contradicted(self, sentence: str) -> str | None:
        """Why a sentence of a page cannot be true, if the rules can tell."""
        if broken := self.sentence(sentence):
            return broken
        lowered = f" {self._bare(sentence)} "
        for subject in {about for _, about, amounts, _ in self.facts if amounts}:
            if lowered.startswith(f" {subject} "):
                found = self.judge(Claim(subject=subject, attribute="", value="", statement=sentence))
                if found.kind == "conflict":
                    return found.reason
        return None

    def judge(self, claim: Claim) -> Finding:
        broken = self.sentence(claim.statement)
        if broken:
            return Finding("conflict", broken)
        said = quantities(claim.statement, self.year, self.money)
        if any(int(float(y)) > self.year for y in said.get("year", [])) and PAST.search(claim.statement):
            return Finding("conflict", f"It is {self.year}, so this has not happened yet.")

        subject = self._name(claim.subject)
        topic = meanings(f"{claim.attribute} {claim.statement}") - meanings(claim.subject)
        touches = False
        for fact, about, amounts, fact_topic in self.facts:
            same_subject = about == subject or self._bare(fact["statement"]).startswith(subject + " ")
            shared = topic & fact_topic
            if same_subject and fact["attribute"].lower() == "population" and LIVING.search(claim.statement):
                shared = shared | {"home"}  # "has 90,000 residents" shares no word with "4 million people live in"
            if same_subject and stems(claim.value) and stems(claim.value) <= stems(fact["statement"]) \
                    and not said:
                return Finding("known")
            if same_subject and shared:
                touches = True
                # "It took place in 2131" is about when, whatever words are used for that.
                same_point = shared & meanings(fact["attribute"]) or fact["attribute"].lower() == "year" or len(shared) > 2
                same_time = "year" not in said or "year" in amounts
                for unit in said.keys() & amounts.keys():
                    if unit == "year" and len(said) > 1 and len(amounts) == 1:
                        continue  # the year only dates some other amount
                    if set(said[unit]) <= set(amounts[unit]):
                        return Finding("known")
                    # Many things have dates and prices, so those must be about the same thing.
                    if unit in ("year", "money") and not same_point:
                        continue
                    if same_time and len(said[unit]) == len(amounts[unit]):
                        return Finding("conflict", f"Canon already says: {fact['statement']}")
            elif len(shared) >= 2 and stems(fact["subject"]) <= stems(claim.statement):
                touches = True
        if touches or any(name <= stems(claim.subject) for name in self.subjects):
            return Finding("unsure")
        return Finding("clear")
