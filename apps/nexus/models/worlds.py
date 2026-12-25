"""What the model reports at each stage of finding a universe. Kept short: it writes 30 to 45 tokens a second."""
from typing import Annotated, Literal

from pydantic import BaseModel, Field

from models.drafts import Short

LINE = 240
Word = Annotated[str, Field(max_length=48)]
Line = Annotated[str, Field(max_length=LINE)]
Passage = Annotated[str, Field(max_length=420)]


class Ground(BaseModel):
    """What is true there that is not true here."""

    name: Word = Field(description="What its people call their country or world, 1 to 4 words")
    tagline: Short = Field(description="What a traveller should know first, under 12 words")
    premise: Passage = Field(description="What is different here and how people live with it, 2 or 3 sentences")
    nature: list[Line] = Field(min_length=2, max_length=3, description="Laws of nature that differ from ours, one sentence each")
    society: list[Line] = Field(min_length=3, max_length=4, description="Rules everybody lives by because of that, one sentence each")


class Body(BaseModel):
    name: Word
    role: Line = Field(description="What it does, and one odd habit, under 20 words")


class Price(BaseModel):
    thing: Word = Field(description="An everyday purchase, e.g. 'loaf of bread'")
    amount: int = Field(ge=1, le=100000)


class Order(BaseModel):
    """Who runs it and how people live."""

    capital: Word
    government: Line = Field(description="How the place is ruled, one sentence")
    ruler: Word = Field(description="Full name of whoever is in charge")
    office: Word = Field(description="That person's title")
    money: Word = Field(description="Name of the currency, plural")
    economy: Line = Field(description="What the place lives on, one sentence")
    institutions: list[Body] = Field(min_length=3, max_length=4)
    peoples: list[Body] = Field(min_length=2, max_length=3, description="Communities or cultures that share the place")
    technology: list[Line] = Field(min_length=2, max_length=3, description="How things work here, one sentence each")
    customs: list[Line] = Field(min_length=2, max_length=3, description="What a guest would get wrong, one sentence each")
    prices: list[Price] = Field(min_length=3, max_length=3)


class Event(BaseModel):
    year: int
    event: Line = Field(description="What happened, under 25 words, without the year")


class Person(BaseModel):
    name: Word
    role: Line = Field(description="Who they are, with one human weakness, under 20 words")
    died: int = Field(description="Year of death, or 0 if alive")


class Past(BaseModel):
    """How it came to be this way."""

    events: list[Event] = Field(min_length=5, max_length=6, description="Oldest first. The first one is where its history left ours")
    people: list[Person] = Field(min_length=4, max_length=5)


class Station(BaseModel):
    name: Word = Field(description="What people call the site")
    host: Word = Field(description="One short lowercase word for its address")
    kind: Literal["bank", "encyclopedia", "market", "shop", "news", "forum", "office", "personal", "venue", "service"]
    description: Line = Field(description="What it is for and who runs it")
    look: Line = Field(description="How the site itself looks on screen: colours, lettering, how old or cared for")


class Wires(BaseModel):
    """What its internet sounds like, and who is on it."""

    voice: Annotated[str, Field(max_length=260)] = Field(description="How people there write: tone, habits, and what they leave out. Two sentences")
    sites: list[Station] = Field(min_length=5, max_length=5, description="Five different kinds of site")


class Look(BaseModel):
    n: int
    agrees: bool = Field(description="false only if it cannot be true while the laws hold")


class Inspection(BaseModel):
    checks: list[Look] = Field(description="one for every statement, in order")

    def wrong(self) -> set[int]:
        return {check.n for check in self.checks if not check.agrees}


class Breach(BaseModel):
    n: int
    breaks: bool = Field(description="true if it breaks a law or describes the opposite of one")


class Breaches(BaseModel):
    """The same question the other way round, so that the same slip is not made twice."""

    checks: list[Breach] = Field(description="one for every statement, in order")

    def wrong(self) -> set[int]:
        return {check.n for check in self.checks if check.breaks}
