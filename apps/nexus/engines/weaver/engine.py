"""WEAVER: returns the page at an address, writing it if nobody has been there."""
from engines.canon.engine import Canon
from engines.weaver import prompts
from models.drafts import PageDraft
from services.archive import Archive
from services.llm import Model, ModelProblem
from services.sanitize import clean_css, clean_html, read


class Weaver:
    def __init__(self, archive: Archive, model: Model):
        self.archive = archive
        self.model = model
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
                    self._write(universe, address, source_address)
                    page = self.archive.page(universe["id"], address)
                    discovered = True
        self.archive.record_visit(universe["id"], page["id"])
        return page, discovered

    def _write(self, universe: dict, address: str, source_address: str | None) -> None:
        universe_id = universe["id"]
        around = self.archive.surroundings(universe_id, address)
        source = self.archive.page(universe_id, source_address) if source_address else None
        founding = self.archive.founding_facts(universe_id)
        about = " ".join([address.replace("/", " ").replace("-", " ").replace(".", " "),
                          *(link["label"] for link in around["inbound"]),
                          source["title"] if source else ""])
        related = self.archive.discovered_facts(universe_id, about, address.partition("/")[0])
        system = prompts.system(universe, founding)
        limit = self.model.max_prompt_chars
        room = limit - len(system) if limit else None

        ruling = None
        for _ in range(2):  # one retry if the draft contradicts canon
            prompt = prompts.request(address, around, related, source, ruling.rejected if ruling else [], room)
            draft, model = self.model.ask("weaver", system, prompt, PageDraft)
            html = clean_html(draft.html, address)
            links, text = read(html)
            if not text:
                raise ModelProblem("model_error", "The model returned an empty page.")
            ruling = self.canon.review(universe, [*founding, *related], draft, text)
            if not ruling.rejected:
                break

        links.pop(address, None)
        self.archive.save_page(
            universe_id, address, site_name=draft.site_name, site_description=draft.site_description,
            title=draft.title, css=clean_css(draft.css), html=html, model=model, links=links,
            claims=ruling.accepted, dropped=ruling.rejected)
