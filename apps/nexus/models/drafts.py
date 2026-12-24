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


class Conflict(BaseModel):
    claim: int = Field(description="Number of the claim at fault, or -1 if it is in the page text only")
    reason: str = Field(description="What it says and which law or fact it contradicts, in one sentence")
    # Small models list claims only to clear them, so the decision is asked for after the reason.
    contradicts: bool = Field(description="true if both cannot be true, false if they can")


class Verdict(BaseModel):
    conflicts: list[Conflict]
