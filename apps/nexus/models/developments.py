from typing import Annotated, Literal

from pydantic import BaseModel, Field

from models.drafts import Short


class Development(BaseModel):
    """One thing that happened, imagined by the model."""

    domain: Literal["economy", "politics", "culture", "technology", "environment"]
    headline: Short = Field(description="Under 8 words")
    statement: Annotated[str, Field(max_length=200)] = Field(description="What happened, one finished sentence in the past tense, with a concrete detail")
    because: int = Field(description="Number of the earlier event that led to it, or -1")
    effect: Literal["good", "bad", "mixed"] = Field(description="For most people there")
