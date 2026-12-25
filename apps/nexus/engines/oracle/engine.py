"""ORACLE: searches one universe's internet, and nothing outside it.

Searching never runs the model. Words are matched by PostgreSQL, meanings by pgvector, and the
rankings are merged. Only when a universe has little to say about something, or the reader wants
more, does ORACLE reach further: the model then reports sites that nobody has come across yet, and
these become part of the world, to be written when somebody opens them.
"""
import re
import time
from math import log, log1p

from engines.canon.inspection import doubt
from engines.canon.recall import relevant
from engines.canon.rules import Rules
from engines.oracle.query import Query, local_names, parse, similar_words
from engines.chronos.world import date_of
from engines.loom.theme import chance
from engines.weaver.engine import sentences
from models.finds import Finds
from services.address import BadAddress, normalize
from services.archive import Archive
from services.llm import Model, ModelProblem
from services.meaning import SIZE
from services.sanitize import read

SHOWN = 20
PER_SITE = 3  # results from one site before others get their turn
# How much each way of matching counts: all the words, any of them, what people here call it, and meaning.
WEIGHTS = {"exact": 0.5, "loose": 0.25, "wider": 0.3, "alike": 1.0}
ALIKE = 0.2  # less than this is what nonsense scores
CLOSE = 0.4  # at least this is about the same thing even if no word is shared
INDEXING = 1.0  # seconds a search may spend on bringing the index up to date
BATCH = 100
NOTHING = [1.0] + [0.0] * (SIZE - 1)  # a direction like any other, near to nothing people ask for
NEWS = re.compile(r"\b(news|newspaper|gazette|press|journal|broadsheet|bulletin|reporter|chronicle|herald|courier)\b", re.I)
LATEST = {"news", "latest", "recent", "recently", "lately", "today", "new"}
ENOUGH = 4  # close results; with fewer, the universe has little to say about it

SYSTEM = """You are the index of an internet that already exists. You report pages that are on it.
- Different sites, different owners, different motives: an office, a shop, somebody with a grudge.
- Titles and excerpts read as the page itself would: dry, specific, finished. An excerpt never describes the page.
- Everything obeys the laws. Nobody explains them.
- Never mention searching, fiction, AI, or our own world."""


class Oracle:
    def __init__(self, archive: Archive, model: Model, meaning):
        self.archive, self.model, self.meaning = archive, model, meaning

    def search(self, universe: dict, raw: str, remember: bool = True) -> dict:
        started = time.perf_counter()
        query, universe_id = parse(raw), universe["id"]
        complete = self.catch_up(universe_id)
        names = local_names(query, self.archive.known_facts(universe_id), universe["name"], self.meaning) if query.words else []
        rows = self.archive.matches(
            universe_id, strict=_strict(query), words=[_any([word]) for word in query.words + query.phrases], names=names,
            beginnings=similar_words(query), barred=_any(query.barred), host=query.host,
            meaning=self.meaning.of(query.plain) if query.plain else None, alike=ALIKE,
            latest=bool(LATEST & {word.lower() for word in query.words}))
        weigh(rows)
        if query.phrases:
            rows = [row for row in rows if row["exact"] is not None]
        best = spread(rank(rows, query, universe.get("now", {}).get("day")))[:SHOWN]
        results = self.archive.excerpts(universe_id, [row["id"] for row in best],
                                        _any([*query.phrases, *query.words, *names]))
        if remember:
            self.archive.record_search(universe_id, query.text, len(results))
        close = sum(row["exact"] is not None or (row["alike"] or 0) >= CLOSE for row in rows)
        return {
            "query": query.text, "also": names, "results": [_shown(row) for row in results],
            "thin": complete and close < ENOUGH, "indexing": not complete, "reached": self.archive.has_reached(universe_id, query.key),
            "can_reach": bool(query.plain) and not query.host,
            "seconds": round(time.perf_counter() - started, 3),
        }

    def catch_up(self, universe_id: str) -> bool:
        """Indexes whatever was written, rewritten or linked to since the last search. That is a page or
        two, unless the index is new and the archive is old. Then some of it is left for the next search."""
        end = time.perf_counter() + INDEXING
        while events := self.archive.unreported(universe_id, BATCH):
            self.archive.report(universe_id, self._reports(universe_id, events))
            if time.perf_counter() > end:
                return False
        while rows := self.archive.unindexed(universe_id, self.meaning.ready(), BATCH):
            self.archive.index(universe_id, [self._entry(row) for row in rows])
            if len(rows) < BATCH:
                break
            if time.perf_counter() > end:
                return False
        return True

    def _reports(self, universe_id: str, events: list[dict]) -> list[dict]:
        """Each event worth mentioning was reported somewhere: by a site that brings news, or by one it is
        about. Nobody has written the report until somebody opens it, but what it says is settled."""
        sites, rows = self.archive.sites(universe_id), []
        press = [site for site in sites if NEWS.search(f"{site['name']} {site['description']}")]
        for event in events:
            own = [site for site in sites if any(site["name"].lower() == name.lower() for name in event["about"])]
            site = chance("report", universe_id, event["seq"]).choice(own or press or sites)
            year, day = date_of(event["began"], event["day"])
            slug = re.sub(r"[^a-z0-9]+", "-", event["headline"].lower()).strip("-")[:50].strip("-")
            words = f"{event['because'] or ''} {event['statement']}".strip()  # the way it happened, and the address says when
            rows.append({"seq": event["seq"], "address": f"{site['host']}/{year}/{day}-{slug}", "title": event["headline"], "site_name": site["name"],
                         "words": words, "meaning": self.meaning.of(f"{event['headline']}. {event['statement']}") or (NOTHING if self.meaning.ready() else None)})
        return rows

    def _entry(self, row: dict) -> dict:
        html = row.pop("html")
        words = (body(html) if html is not None else row["words"]).replace("⟦", "[").replace("⟧", "]")
        vector = self.meaning.of(f"{row['title']}. {row['site_name']}. {words[:1500]}")
        if vector is None and self.meaning.ready():  # not one known word, which must not look like "not indexed yet"
            vector = NOTHING
        return {**row, "words": words, "meaning": vector}

    # Reaching further

    def reach(self, universe: dict, raw: str) -> dict:
        """Finds pages about something that nobody has come across. Once for each query."""
        query, universe_id = parse(raw), universe["id"]
        if query.plain and not query.host and not self.archive.has_reached(universe_id, query.key):
            facts, sites = self.archive.known_facts(universe_id), self.archive.sites(universe_id)
            prompt = _ask(universe, query, facts, sites)
            for _ in range(2):
                answer, _ = self.model.ask("oracle", SYSTEM, prompt, Finds)
                if finds := self._sound(universe, answer, facts, sites):
                    break
            else:
                raise ModelProblem("bad_answer", "Nothing that came back could be made out.")
            self.archive.save_reach(universe_id, query.key, finds)
        return self.search(universe, raw, remember=False)

    def _sound(self, universe: dict, answer: Finds, facts: list[dict], sites: list[dict]) -> list[dict]:
        """The pages that can exist here: an address of this internet, and nothing against canon."""
        ending = universe["entry_address"].partition("/")[0].rpartition(".")[2]
        by_name = {site["name"].lower(): site["host"] for site in sites}
        known = {site["host"]: site["name"] for site in sites}
        rules, found = Rules(universe, facts), {}
        for page in answer.pages:
            word = re.sub(r"[^a-z0-9-]", "", page.host.lower().split("://")[-1].removeprefix("www.").split(".")[0].replace(" ", "-")).strip("-")
            host = by_name.get(page.site_name.lower()) or f"{word}.{ending}"
            path = re.sub(r"[^a-z0-9/-]+", "-", page.path.lower()).strip("-/")
            try:
                address = normalize(f"{host}/{path}")
            except BadAddress:
                continue
            said = [s for text in (page.title, page.excerpt) for s in sentences(text)]
            if not page.excerpt.strip() or not page.title.strip() or any(rules.contradicted(s) for s in said):
                continue
            found.setdefault(address, {
                "address": address, "host": host, "site_name": known.get(host, page.site_name), "title": page.title.strip(),
                "words": page.excerpt.strip(), "description": f"{page.site_name}. Known for: {page.title.strip()}",
                "style_notes": f"{page.kind}."})
        free = [found[address] for address in self.archive.unwritten(universe["id"], list(found))]
        gone = doubt(self.model, universe["genesis"]["laws"], [find["words"] for find in free], universe["year"]) if free else set()
        return [find for find in free if find["words"] not in gone]


def body(html: str) -> str:
    """The text of a page without its heading and menu, which are the same on the whole site."""
    own = re.sub(r"<(header|nav|h1)\b.*?</\1>", " ", html, flags=re.S)
    return read(own)[1] or read(html)[1]


def weigh(rows: list[dict]) -> None:
    """Adds up the words each page has. The fewer pages have a word, the more it says: where
    everything is about dreams, "dream" says nothing."""
    for way, found in (("loose", "words"), ("wider", "names")):
        for row in rows:
            total = sum(score * log(1 + (row["known"] - n + 0.5) / (n + 0.5)) for score, n in zip(row[found], row[f"having_{found}"]))
            row[way] = total or None


def rank(rows: list[dict], query: Query, today: int | None = None) -> list[dict]:
    """Merges the ways of matching. Their scores cannot be compared with each other, so each counts as a
    share of the best score of its kind. Merging by position was measured too, and was worse."""
    total = {row["id"]: 0.0 for row in rows}
    for way, weight in WEIGHTS.items():
        best = max((row[way] for row in rows if row[way]), default=None)
        for row in rows:
            if best and row[way]:
                total[row["id"]] += weight * row[way] / best
    wanted = query.plain.lower()
    for row in rows:
        if wanted and wanted in (row["title"].lower(), row["site_name"].lower(), row["address"], row["address"].partition(".")[0]):
            total[row["id"]] *= 2 if "/" in row["address"] else 3
        total[row["id"]] *= 1 + 0.04 * log1p(row["inbound"]) + (0.05 if row["opened"] else 0)
        if today is not None and row.get("happened") is not None:  # news ages, unless it is news that was asked for
            age = max(today - row["happened"], 0) / 365
            total[row["id"]] = total[row["id"]] * (1 + 0.15 / (1 + age)) + (2 / (1 + 4 * age) if LATEST & {word.lower() for word in query.words} else 0)
    return sorted(rows, key=lambda row: (-total[row["id"]], row["id"]))


def spread(rows: list[dict]) -> list[dict]:
    """No more than a few results of one site, until every other site has had its say."""
    count: dict[str, int] = {}
    first, later = [], []
    for row in rows:
        host = row["address"].partition("/")[0]
        count[host] = count.get(host, 0) + 1
        (first if count[host] <= PER_SITE else later).append(row)
    return first + later


def _any(terms: list[str]) -> str:
    """For websearch_to_tsquery, which never fails whatever it is given."""
    return " OR ".join('"' + term.replace('"', " ") + '"' for term in terms)


def _strict(query: Query) -> str:
    return " ".join([*(f'"{phrase}"' for phrase in query.phrases), *(word.replace('"', " ") for word in query.words)])


def _shown(row: dict) -> dict:
    parts = [{"text": part.strip("⟦⟧"), "hit": part.startswith("⟦")} for part in re.split(r"(⟦[^⟧]*⟧)", row["excerpt"]) if part]
    return {"address": row["address"], "title": row["title"], "site_name": row["site_name"], "opened": row["opened"], "excerpt": parts}


def _ask(universe: dict, query: Query, facts: list[dict], sites: list[dict]) -> str:
    world = universe["genesis"]
    known = relevant([fact["statement"] for fact in facts], query.plain, 7)
    laws = "\n".join(f"- {law}" for law in world["laws"])
    return "\n\n".join([
        f"{universe['name']}, in the year {universe['year']}. {world['premise'].strip()}", f"Laws:\n{laws}",
        f"How people write there: {world['voice'].strip()}",
        *(["True things:\n" + "\n".join(f"- {line}" for line in known)] if known else []),
        "These sites have been searched already, so leave them out: " + ", ".join(site["name"] for site in sites[:12]) + ".",
        f'Somebody there looks for: "{query.plain}"\n\nReport pages that answer it, each on a different site that is not named above.'])
