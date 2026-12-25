from typing import Annotated

from pydantic import BaseModel, Field

from models.drafts import Short
from models.worlds import LINE


class Dressing(BaseModel):
    """How a mystery is told. It has no part in the solution."""

    title: Short = Field(description="What somebody would call this in a private journal, 2 to 5 words")
    account: Annotated[str, Field(max_length=LINE)] = Field(description="How the object looks and what it is like to have it in the room, two short sentences")
    whisper: Annotated[str, Field(max_length=120)] = Field(description="One quiet sentence somebody wrote about it and crossed out")
