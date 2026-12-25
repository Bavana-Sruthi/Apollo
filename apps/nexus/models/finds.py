from typing import Annotated, Literal

from pydantic import BaseModel, Field

from models.drafts import Short


class Find(BaseModel):
    site_name: Short = Field(description="What people call the site")
    host: Annotated[str, Field(max_length=48)] = Field(description="One short lowercase word for its address")
    kind: Literal["bank", "encyclopedia", "market", "shop", "news", "forum", "office", "personal", "venue", "service"]
    path: Annotated[str, Field(max_length=60)] = Field(description="Path of the page, 1 or 2 lowercase words joined by hyphens")
    title: Short = Field(description="Title of the page")
    excerpt: Annotated[str, Field(max_length=200)] = Field(description="A sentence or two copied from the page, with a specific detail")


class Finds(BaseModel):
    pages: list[Find] = Field(min_length=4, max_length=5)
