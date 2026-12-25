"""What the model decides about somebody, once, and what they keep of a correspondence."""
from typing import Annotated

from pydantic import BaseModel, Field

from models.drafts import Short

Phrase = Annotated[str, Field(max_length=140)]


class Opinion(BaseModel):
    about: Short = Field(description="Something ordinary people there argue about")
    view: Phrase = Field(description="What they think of it, stubbornly, in their own words")


class Tie(BaseModel):
    name: Short = Field(description="Full name of someone from the list")
    relation: Short = Field(description="What that person is to them, e.g. 'former landlord'")
    feeling: Phrase = Field(description="What they think of that person")


class Persona(BaseModel):
    """Somebody who lives there."""

    name: Short = Field(description="Their full name")
    occupation: Short = Field(description="What they do all day, under 10 words")
    detail: Phrase = Field(description="Something small and specific about their life at home or at work")
    wants: Phrase = Field(description="What they want at the moment, something small and concrete")
    opinions: list[Opinion] = Field(min_length=2, max_length=3)
    ignorant_of: list[Short] = Field(min_length=2, max_length=3, description="Subjects they know nothing about")
    ties: list[Tie] = Field(max_length=2)


class Recollection(BaseModel):
    summary: Annotated[str, Field(max_length=420)] = Field(description="What has passed between them so far, in three short sentences")
    promised: list[Phrase] = Field(max_length=2, description="Anything either of them promised to do, if anything")
