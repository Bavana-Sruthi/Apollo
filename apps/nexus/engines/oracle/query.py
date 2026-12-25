"""Understands what was typed into the search box, and what this universe would call it."""
import re
from dataclasses import dataclass, field

from engines.canon.recall import SAME, STOPWORDS, relevant, stem

NEAR = 0.3  # how alike a query and a fact must be for the fact to say what the query is about
CLEARLY = 1.4  # and how much more alike than any other subject
# Subjects of founding facts that are headings, not names of anything.
HEADINGS = ("customs of ", "technology of ", "events of ")


@dataclass
class Query:
    text: str  # as it was typed, tidied
    words: list[str] = field(default_factory=list)  # wanted
    phrases: list[str] = field(default_factory=list)  # in quotes, so required
    barred: list[str] = field(default_factory=list)  # -word
    host: str | None = None  # site:host

    @property
    def key(self) -> str:
        return self.text.lower()

    @property
    def plain(self) -> str:
        return " ".join([*self.phrases, *self.words])


def parse(raw: str) -> Query:
    query = Query(" ".join(raw.split()))
    rest = query.text
    if site := re.search(r"(?:^|\s)site:(\S+)", rest, re.I):
        query.host = site[1].lower().split("/")[0]
        rest = rest.replace(site[0], " ")
    query.phrases = [phrase.strip() for phrase in re.findall(r'(?<!-)"([^"]+)"', rest) if phrase.strip()]
    rest = re.sub(r'-?"[^"]*"?', " ", rest)
    for word in rest.split():
        if word.startswith("-") and len(word) > 1:
            query.barred.append(word[1:])
        elif word not in ("OR", "AND") and re.search(r"\w", word):
            query.words.append(word)
    return query


def similar_words(query: Query) -> list[str]:
    """Beginnings of words that mean the same as one of the query's."""
    wanted = {stem(word.lower()) for word in query.words}
    return sorted({other for group in SAME if group & wanted for other in group - wanted})


def local_names(query: Query, facts: list[dict], universe: str, meaning) -> list[str]:
    """What people here call the thing, if one fact is clearly about it: the subject of that fact.

    Someone who asks for the interest rate is shown pages about the lull rate."""
    asked = meaning.of(query.plain)
    near: dict[str, float] = {}
    for fact in facts:
        if asked and (vector := meaning.of(fact["statement"])):
            alike = sum(a * b for a, b in zip(asked, vector))
            near[fact["subject"]] = max(alike, near.get(fact["subject"], 0))
    if not asked:  # no word vectors, so go by the words
        near = {fact["subject"]: 1 for fact in facts if fact["statement"] in relevant([f["statement"] for f in facts], query.plain, 1)}
    best = sorted(near, key=lambda subject: -near[subject])[:2]
    if not best or near[best[0]] < NEAR or (len(best) > 1 and near[best[0]] < CLEARLY * near[best[1]]):
        return []
    name = best[0]
    typed = {stem(word) for word in re.findall(r"[\w']+", query.plain.lower())}
    words = {stem(word) for word in re.findall(r"[\w']+", name.lower()) if word not in STOPWORDS}
    known = not words - typed or name.lower() == universe.lower() or name.lower().startswith(HEADINGS) or "." in name
    return [] if known else [name]
