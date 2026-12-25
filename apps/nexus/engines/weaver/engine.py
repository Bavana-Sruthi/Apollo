"""WEAVER: returns the page at an address, writing it if nobody has been there."""
import re

from engines.canon.engine import Canon, Ruling
from engines.canon.recall import stems
from engines.canon.rules import Rules, checks
from engines.loom import theme as themes
from engines.loom.render import post_parts, weave
from engines.weaver import prompts
from models.drafts import LINE_LIMIT, Claim, FirstPageContent, PageContent, PageDraft
from services.address import BadAddress, normalize
from services.archive import Archive
from services.llm import Model, ModelProblem
from services.sanitize import clean_css, clean_html, read


def sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+", text) if part.strip()]


def page_sentences(html: str) -> list[str]:
    """Sentences of a page, not running on from one element into the next."""
    parts = re.split(r"</(?:p|li|td|th|h[1-6]|div|blockquote|figcaption|dt|dd)>", html)
    return [sentence for part in parts for sentence in sentences(read(part)[1])]


def _whole(lines: list[str]) -> list[str]:
    """Repairs lines that ran into the length limit: the unfinished sentence goes, and so
    does the rest of it, which models tend to continue in the next line."""
    out, cut = [], False
    for line in lines:
        if cut and re.match(r"\s*[^A-ZÀ-Þ0-9\s]", line):
            line = re.sub(r"^.*?(?:[.!?]\s+|$)", "", line, count=1, flags=re.S)
        cut = len(line) >= LINE_LIMIT - 2 and not re.search(r"[.!?'\"”’)]\s*$", line)
        if cut:
            kept = re.match(r"(.*[.!?])\s", line, re.S)
            line = kept[1] if kept else line.rpartition(" ")[0] + "…"
        out.append(line)
    return out


def _bare(line: str) -> str:
    return re.sub(r"\[([^\]\[]+)\]\([^)\s]+\)", r"\1", line).replace("*", "")


class Weaver:
    def __init__(self, archive: Archive, model: Model, page_format: str = "html"):
        self.archive = archive
        self.model = model
        self.page_format = page_format
        self.canon = Canon(archive, model)

    def visit(self, universe: dict, address: str, source_address: str | None = None) -> tuple[dict, bool]:
        """The page, and whether this visit is the one that discovered it."""
        page = self.archive.page(universe["id"], address)
        discovered = False
        if not page:
            with self.archive.writing(universe["id"], address):
                # Someone else may have finished it while this request waited.
                page = self.archive.page(universe["id"], address)
                if not page:
                    written = self._from_draft(universe, address) or self._compose(universe, address, source_address)
                    self.archive.save_page(universe["id"], address, **written)
                    page = self.archive.page(universe["id"], address)
                    discovered = True
        self.archive.record_visit(universe["id"], page["id"])
        return page, discovered

    def prepare(self, universe: dict, address: str, source_address: str | None = None) -> None:
        """Writes a page ahead of time. It is not part of the world until someone visits it."""
        with self.archive.writing(universe["id"], address):
            if self.archive.unwritten(universe["id"], [address]):
                written = self._compose(universe, address, source_address)
                written["claims"] = [claim.model_dump() for claim in written["claims"]]
                self.archive.save_draft(universe["id"], address, written)

    def rewrite(self, universe: dict, address: str, from_edition: int) -> dict:
        """A new edition of a page. Asking twice about the same edition gives one new edition."""
        with self.archive.writing(universe["id"], address):
            page = self.archive.page(universe["id"], address)
            if page["edition"] == from_edition:
                written = self._compose(universe, address, None, page)
                for key in ("site_name", "site_description", "theme"):
                    written.pop(key)
                self.archive.save_edition(universe["id"], page["id"], **written)
            return self.archive.page(universe["id"], address)

    def _from_draft(self, universe: dict, address: str) -> dict | None:
        draft = self.archive.draft(universe["id"], address)
        if not draft:
            return None
        # The world may have moved on since it was written, so what it claims is checked again.
        claims = [Claim(**claim) for claim in draft["claims"]]
        known = self.archive.facts_with_keys(universe["id"], claims)
        rules = Rules(universe, [*self.archive.founding_facts(universe["id"]), *known.values()])
        if any(rules.contradicted(sentence) for sentence in page_sentences(draft["html"])):
            return None
        return {**draft, "claims": [claim for claim in claims if rules.judge(claim).kind != "conflict"]}

    def _compose(self, universe: dict, address: str, source_address: str | None, old: dict | None = None) -> dict:
        """Everything `save_page` needs, checked against canon but not saved."""
        universe_id = universe["id"]
        around = self.archive.surroundings(universe_id, address)
        source = self.archive.page(universe_id, source_address) if source_address else None
        founding = self.archive.founding_facts(universe_id)
        about = " ".join([address.replace("/", " ").replace("-", " ").replace(".", " "),
                          *(link["label"] for link in around["inbound"]),
                          source["title"] if source else ""])
        related = self.archive.discovered_facts(universe_id, about, address.partition("/")[0])
        mine = self.archive.facts_from(old["id"]) if old else None
        facts = [*founding, *related, *(mine or [])]
        by_words = self.page_format == "content"
        if by_words:
            system, shape = prompts.words_system(universe), PageContent if around["site"] else FirstPageContent
        else:
            system, shape = prompts.system(universe, founding), PageDraft
        limit = self.model.max_prompt_chars
        room = limit - len(system) if limit else None

        rejected: list[dict] = []
        for attempt in range(2):  # one retry if the draft contradicts canon
            if by_words:
                look = self._look(universe, around["site"])
                prompt = prompts.words_request(universe, address, around, facts, source, rejected,
                                               look and look["layout"], mine, old["day"] if old else 0)
            else:
                prompt = prompts.request(address, around, related, source, rejected, room)
            draft, model = self.model.ask("weaver", system, prompt, shape)
            if isinstance(draft, PageDraft):
                written = self._from_html(address, draft)
                ruling = self.canon.review(universe, facts, draft.claims, page_sentences(written["html"]))
                if not ruling.rejected:
                    break
            else:
                ruling = self._mend(universe, facts, draft)
                # What is left after cutting the contradictions is usually still a page.
                if len(draft.blocks) >= 2 or attempt:
                    written = self._from_words(universe, address, around, draft)
                    break
            rejected = ruling.rejected
        return {**written, "model": model, "claims": ruling.accepted, "dropped": ruling.rejected}

    @staticmethod
    def _from_html(address: str, draft: PageDraft) -> dict:
        html = clean_html(draft.html, address)
        links, text = read(html)
        if not text:
            raise ModelProblem("model_error", "The model returned an empty page.")
        links.pop(address, None)
        return {"site_name": draft.site_name, "site_description": draft.site_description, "title": draft.title,
                "css": clean_css(draft.css), "html": html, "links": links, "content": None, "theme": None}

    # Pages written as words

    @staticmethod
    def _look(universe: dict, site: dict | None) -> dict | None:
        """How the site looks, or None if that depends on what the model decides the site is."""
        if not site:
            return None
        return site["theme"] or themes.choose(
            site["host"], site["name"], site["description"], site["style_notes"],
            site["style_notes"].partition(".")[0], universe["genesis"].get("identity"))

    def _mend(self, universe: dict, facts: list[dict], draft: PageContent) -> Ruling:
        """Cuts whatever contradicts canon out of the draft, instead of paying for another one."""
        habits = [(re.compile(rule["write"]), rule["as"]) for rule in checks(universe).get("spelling", [])]

        def spell(text: str) -> str:
            for wrong, right in habits:
                text = wrong.sub(right, text)
            return text

        draft.title, draft.tagline = spell(draft.title), spell(draft.tagline)
        for detail in draft.details:
            detail.value = spell(detail.value)
        for block in draft.blocks:
            block.lines = [spell(line) for line in _whole(block.lines)]
        lines = [_bare(line) for block in draft.blocks for line in block.lines]
        text = [s for line in [draft.title, draft.tagline, *lines] for s in sentences(line)]
        ruling = self.canon.review(universe, facts, [detail.claim() for detail in draft.details], text)
        wrong = {claim["sentence"] for claim in ruling.rejected if "sentence" in claim}
        told = [detail for detail in draft.details
                if any(claim["claim"] == detail.claim().statement for claim in ruling.rejected)]

        rules = Rules(universe, facts)

        def fine(line: str, spoken: bool = False) -> bool:
            bare = _bare(line)
            if spoken and rules.silenced(post_parts(bare)[0]):
                return False
            return not (wrong & set(sentences(bare)) or any(
                detail.value.lower() in bare.lower() and stems(detail.subject) & stems(bare) for detail in told))

        written: set[str] = set()

        def fresh(line: str) -> bool:
            """A small model sometimes writes a line, and then writes it again."""
            plain = " ".join(re.findall(r"\w+", _bare(line).lower()))
            again = len(plain) > 24 and plain in written
            written.add(plain)
            return not again

        for block in draft.blocks:
            block.lines = [line for line in block.lines if line.strip() and fine(line, block.kind == "posts") and fresh(line)]
        draft.blocks = [block for block in draft.blocks if len(block.lines) > (block.kind == "table")]
        if draft.tagline and not fine(draft.tagline):
            draft.tagline = ""
        return ruling

    def _from_words(self, universe: dict, address: str, around: dict, draft: PageContent) -> dict:
        if not draft.blocks:
            raise ModelProblem("model_error", "The model returned an empty page.")
        site, host = around["site"], address.partition("/")[0]
        names = {other["name"]: other["host"] for other in around["others"]}
        name = site["name"] if site else draft.site_name
        description = site["description"] if site else draft.site_description
        look = self._look(universe, site) or themes.choose(
            host, name, description, kind=draft.site_kind, world=universe["genesis"].get("identity"))
        if not look["nav"]:
            look = {**look, "nav": self._own_pages(address, draft)}
        html, css = weave(address, name, universe["year"], look, draft, names)
        html = clean_html(html, address)
        links = read(html)[0]
        links.pop(address, None)
        return {"site_name": name, "site_description": description, "title": _bare(draft.title), "css": clean_css(css),
                "html": html, "links": links, "content": draft.model_dump(), "theme": look}

    @staticmethod
    def _own_pages(address: str, draft: PageContent) -> list[list[str]]:
        """The links to this site's other pages, which become the menu every page of it has."""
        found = {}
        for link in draft.links:
            try:
                target = normalize(link.address, base=address)
            except BadAddress:
                continue
            if "/" in target and target.partition("/")[0] == address.partition("/")[0]:
                found.setdefault(target, link.label)
        return [[label, target] for target, label in list(found.items())[:4]]
