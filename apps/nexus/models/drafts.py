from typing import Annotated, Literal

from pydantic import BaseModel, Field


class Claim(BaseModel):
    subject: str = Field(description="The one thing this is about, e.g. 'Odalys Venn'")
    attribute: str = Field(description="A property with exactly one value, e.g. 'founded' or 'asking price'")
    value: str = Field(description="The value alone, as short as possible, e.g. '2101'")
    statement: str = Field(description="The fact as one standalone sentence")


class PageDraft(BaseModel):
    title: str
    site_name: str
    site_description: str = Field(description="One sentence on what the whole site is")
    css: str = Field(description="The page's stylesheet, without <style> tags")
    html: str = Field(description="Contents of <body>, without the body tag")
    claims: list[Claim] = Field(description="New, lasting facts this page establishes")


# Without a limit, a small model can get stuck repeating itself inside one string.
Short = Annotated[str, Field(max_length=90)]
Middling = Annotated[str, Field(max_length=180)]
LINE_LIMIT = 400
Line = Annotated[str, Field(max_length=LINE_LIMIT)]


class Block(BaseModel):
    kind: Literal["text", "list", "table", "posts", "quote", "notice"]
    heading: Short
    lines: list[Line] = Field(min_length=2, max_length=6, description=(
        "text: a paragraph each. list: an item each. table: cells split by |, first line is the column names. "
        "posts: name | time | message. quote: what was said, then who said it. notice: small print"))


class Link(BaseModel):
    label: Short = Field(description="Words that make a reader want to click")
    address: Short = Field(description="host/path")


class Detail(BaseModel):
    subject: Short = Field(description="Full name of a person, place or thing you invented")
    attribute: Short = Field(description="One property, e.g. 'opened' or 'price'")
    value: Short = Field(description="Its value, as short as possible")

    def claim(self) -> Claim:
        return Claim(subject=self.subject, attribute=self.attribute, value=self.value,
                     statement=f"{self.subject}: {self.attribute} {self.value}.")


class PageContent(BaseModel):
    """A page's words. LOOM decides how they look."""

    title: Short = Field(description="Heading of this page, not the name of the site")
    tagline: Middling = Field(description="One dry line under it")
    blocks: list[Block] = Field(min_length=4, max_length=5)
    links: list[Link] = Field(min_length=3, max_length=6)
    details: list[Detail] = Field(max_length=4, description="Lasting facts about things you invented here")


class _Site(BaseModel):
    site_name: Short = Field(description="What people call the site, not its address")
    site_description: Middling = Field(description="What the whole site is, in one sentence")
    site_kind: Literal["bank", "encyclopedia", "market", "shop", "news", "forum", "office", "personal", "venue", "service"]


class FirstPageContent(PageContent, _Site):
    """Also settles what a site nobody has visited before is."""


class Conflict(BaseModel):
    claim: int = Field(description="Number of the claim at fault, or -1 if it is in the page text only")
    reason: str = Field(description="What it says and which law or fact it contradicts, in one sentence")
    # Small models list claims only to clear them, so the decision is asked for after the reason.
    contradicts: bool = Field(description="true if both cannot be true, false if they can")


class Verdict(BaseModel):
    conflicts: list[Conflict]
