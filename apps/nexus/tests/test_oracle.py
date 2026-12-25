"""Searching a universe's internet: what is found, in what order, and what is only found further out."""
import json
import re
from array import array

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from engines.oracle import engine
from engines.oracle.engine import Oracle, body, rank, spread, weigh
from engines.oracle.query import local_names, parse
from engines.weaver import prompts
from engines.weaver.engine import Weaver
from models.finds import Finds
from models.worlds import Breaches, Inspection
from services import meaning as meanings
from services.fake_model import FakeModel
from services.llm import ModelProblem
from services.meaning import SIZE, Meaning, split
from services.settings import Settings
from tests.test_genesis import discover
from tests.test_words import Writer, rows, words

DREAMS = "U-00001"
TOPICS = [{"interest", "lull", "rate"}, {"newspaper", "news", "financial"}, {"caffeine", "coffee", "espresso"},
          {"awake", "insomnia", "sleepless"}, {"nightmare", "nightmares", "dread"}]


class Topics:
    """Stands in for the word vectors: texts about the same topic are alike."""

    def ready(self):
        return True

    def of(self, text):
        found = [float(bool(topic & set(split(text)))) for topic in TOPICS]
        size = sum(found) ** 0.5
        return [value / size for value in found] + [0.0] * (SIZE - len(TOPICS)) if size else None


class Wordless(Topics):
    def ready(self):
        return False

    def of(self, text):
        return None


class Forbidden(FakeModel):
    def ask(self, *_):
        raise AssertionError("searching must not use the model")


@pytest.fixture
def dreams(archive):
    return archive.universe(DREAMS)


def oracle(archive, model=None, meaning=None):
    return Oracle(archive, model or Forbidden(), meaning or Topics())


def addresses(answer):
    return [result["address"] for result in answer["results"]]


def test_queries_are_understood():
    query = parse('  "last coin"  burial -bank site:Sleepedia.uni/x OR ')
    assert (query.phrases, query.words, query.barred, query.host) == (["last coin"], ["burial"], ["bank"], "sleepedia.uni")
    for odd in ('"', '-', "''", "a:b & | !", "%s {} \\", "<->", "-" * 50, '"" ""'):
        parse(odd)


def test_sites_nobody_has_opened_are_found_without_a_model(archive, dreams):
    answer = oracle(archive).search(dreams, "marketplace")
    assert addresses(answer)[0] == "nightmarket.uni" and not answer["results"][0]["opened"]
    assert any(part["hit"] and part["text"] == "Marketplace" for part in answer["results"][0]["excerpt"])


def test_things_are_found_by_meaning(archive, dreams):
    assert "dreamwatch.uni" in addresses(oracle(archive).search(dreams, "newspaper"))
    assert "dreamwatch.uni" not in addresses(oracle(archive, meaning=Wordless()).search(dreams, "newspaper"))


def test_the_words_of_the_place_are_searched_too(archive, dreams):
    assert local_names(parse("caffeine"), archive.known_facts(DREAMS), dreams["name"], Topics()) == ["coffee"]
    answer = oracle(archive).search(dreams, "interest")
    assert "lull rate" in answer["also"] and "dreamwatch.uni" in addresses(answer)


def test_without_vectors_words_are_enough_and_meanings_are_added_later(archive, dreams):
    assert addresses(oracle(archive, meaning=Wordless()).search(dreams, "encyclopedia"))[0] == "sleepedia.uni"
    assert rows(archive, "SELECT count(*) n FROM findings WHERE meaning IS NOT NULL")[0]["n"] == 0
    oracle(archive).search(dreams, "newspaper")
    assert rows(archive, "SELECT count(*) n FROM findings WHERE meaning IS NOT NULL")[0]["n"] == 5


@pytest.mark.parametrize("odd", ['"', "-", "' OR 1=1 --", "a & | ! b:*", "%s %(u)s", "<b>x</b>", "đ40", "夢", "the of and", "-bank", "site:", "⟦x⟧"])
def test_nothing_typed_breaks_it(archive, dreams, odd):
    assert isinstance(oracle(archive).search(dreams, odd)["results"], list)


def test_operators(archive, dreams):
    find = oracle(archive).search
    assert addresses(find(dreams, "site:sleepedia.uni")) == ["sleepedia.uni"]
    assert "insomnia.club" in addresses(find(dreams, "sleep"))
    assert "insomnia.club" not in addresses(find(dreams, "sleep -forum"))
    assert addresses(find(dreams, '"people who cannot sleep"')) == ["insomnia.club"]
    assert addresses(find(dreams, '"sleep cannot who"')) == []


def test_written_pages_replace_what_was_only_heard_of(archive, dreams):
    weaver = Weaver(archive, Writer(words(), words()), "content")
    page, _ = weaver.visit(dreams, "sleepedia.uni")
    find = oracle(archive).search
    first = find(dreams, page["title"])["results"][0]
    assert first["address"] == "sleepedia.uni" and first["opened"] and first["title"] == page["title"]
    unopened = {row["address"] for row in rows(archive, "SELECT address FROM findings WHERE page_id IS NULL")}
    assert set(archive.links_from(page["id"])) <= unopened  # what it links to is known by its link
    archive.save_edition(DREAMS, page["id"], title="Ferrets", css="", html="<p>Only ferrets now.</p>", model="m", links={},
                         claims=[], dropped=[], content=None)
    assert addresses(find(dreams, "ferrets")) == ["sleepedia.uni"]
    archive.show_edition(DREAMS, page["id"], 1)
    assert addresses(find(dreams, "ferrets")) == []


def test_an_old_archive_is_indexed_a_little_at_a_time(archive, dreams, monkeypatch):
    with archive.pool.connection() as db:
        db.execute("""INSERT INTO pages (universe_id, site_id, address, title, css, html, model)
                      SELECT universe_id, id, 'sleepedia.uni/' || n, '☃', '', '<p>☃ ferret' || n || '</p>', 'm'
                      FROM sites, generate_series(1, 250) n WHERE host = 'sleepedia.uni'""")
    monkeypatch.setattr(engine, "INDEXING", 0)
    find = oracle(archive, meaning=Topics()).search
    assert addresses(find(dreams, "ferret250")) == ["sleepedia.uni/250"]  # the newest pages come first
    early = find(dreams, "ferret1")
    assert early["indexing"] and not early["thin"] and early["results"] == []
    done = find(dreams, "ferret1")
    assert not done["indexing"] and addresses(done) == ["sleepedia.uni/1"]
    archive.index = None  # and nothing is ever indexed twice, even if it has no known word
    assert not find(dreams, "ferret1")["indexing"]


def test_menus_are_not_what_a_page_is_about(archive, dreams):
    assert body("<header>Bank</header><main><nav><a>Fees</a></nav><h1>Terms</h1><p>Ferrets.</p></main>") == "Ferrets."
    assert body("<header><h1>All of it</h1></header>") == "All of it"
    excerpt = oracle(archive).search(dreams, "sleepedia")["results"][0]["excerpt"]
    assert "".join(part["text"] for part in excerpt) == "The encyclopedia of dream science, edited by volunteers between naps."


def test_drafts_are_not_in_the_index(archive, dreams):
    archive.save_draft(DREAMS, "secret.uni", {"title": "Zanzibar"})
    assert addresses(oracle(archive).search(dreams, "zanzibar")) == []


def row(n, address="a.uni", inbound=0, opened=False, **scores):
    return {"id": n, "address": address, "title": f"T{n}", "site_name": "S", "inbound": inbound, "opened": opened,
            "exact": None, "loose": None, "wider": None, "alike": None, **scores}


def test_ranking():
    query = parse("lull rate")
    both, words_only, alike = row(1, exact=.1, loose=.1, alike=.8), row(2, exact=.2, loose=.2), row(3, alike=.9)
    assert rank([alike, words_only, both], query)[0]["id"] == 1
    assert [r["id"] for r in rank([row(1, exact=.1), row(2, exact=.1, inbound=9)], query)] == [2, 1]
    named = {**row(9, exact=.05), "site_name": "Lull Rate"}  # its name has all the words, so it matches them
    assert rank([row(1, exact=.1), named, row(2, loose=.5)], query)[0]["id"] == 9
    assert [r["id"] for r in spread([*(row(n, "a.uni/x") for n in range(5)), row(7, "b.uni")])] == [0, 1, 2, 7, 3, 4]


def test_a_word_that_is_everywhere_says_little():
    count = {"known": 9, "having_words": [8, 1], "having_names": []}
    pages = [{**count, "words": [.1, 0], "names": []} for _ in range(8)] + [{**count, "words": [0, .1], "names": []}]
    weigh(pages)
    assert pages[8]["loose"] > 5 * pages[0]["loose"] and pages[0]["wider"] is None


# Reaching further

def finds(*pages):
    base = {"site_name": "Bell Office", "host": "bells", "kind": "office", "path": "permits", "title": "Bell permits",
            "excerpt": "Permits are stamped on Tuesdays."}
    return Finds(pages=[{**base, **page} for page in (*pages, *([{}] * (4 - len(pages))))])


class Reporter(FakeModel):
    def __init__(self, answer, wrong="nothing at all"):
        self.answer, self.prompts, self.wrong = answer, [], wrong

    def ask(self, purpose, system, prompt, shape):
        if shape in (Inspection, Breaches):
            wrong = [self.wrong in line for line in re.findall(r"^\d+\. (.*)$", prompt, re.M)]
            return shape(checks=[{"n": n, "agrees": not out, "breaks": out} for n, out in enumerate(wrong)]), "reporter"
        assert purpose == "oracle"
        self.prompts.append(prompt)
        return self.answer, "reporter"


def test_reaching_adds_sites_to_the_world_once(archive, dreams):
    model = Reporter(finds({"site_name": "Gong & Sons", "host": "https://Gong.com/x", "path": "/Second Hand/", "title": "Used gongs",
                            "excerpt": "Three gongs, one cracked."}))
    find = oracle(archive, model)
    assert find.search(dreams, "gongs")["thin"]
    answer = find.reach(dreams, "Gongs")
    assert addresses(answer)[0] == "gong.uni/second-hand" and answer["reached"]
    assert {"gong.uni", "bells.uni"} <= {site["host"] for site in archive.sites(DREAMS)}
    assert 'looks for: "Gongs"' in model.prompts[0] and "Dreams are legal tender" in model.prompts[0]
    assert find.reach(dreams, "gongs") and len(model.prompts) == 1
    assert rows(archive, "SELECT count(*) n FROM pages")[0]["n"] == 0  # found, not written


def test_what_was_promised_is_what_gets_written(archive, dreams):
    oracle(archive, Reporter(finds())).reach(dreams, "bells")
    model = Writer()
    page, _ = Weaver(archive, model, "content").visit(dreams, "bells.uni/permits")
    assert "Bell permits" in model.prompts[0] and "stamped on Tuesdays" in model.prompts[0]
    assert page["site_name"] == "Bell Office" and page["site_theme"]["layout"] == "bureau"
    assert "listing" not in str(prompts.words_request(dreams, "x.uni", {**archive.surroundings(DREAMS, "x.uni")}, [], None, [], None))
    assert archive.surroundings(DREAMS, "bells.uni/permits")["listing"] is None  # it speaks for itself now


def test_what_cannot_be_is_left_out(archive, dreams):
    answer = finds({"host": "a", "excerpt": "Dr. Imre Halloway teaches here today."}, {"host": "???", "site_name": "!"},
                   {"site_name": "Sleepedia", "host": "wrong", "path": "bells", "title": "Bell"})
    oracle(archive, Reporter(answer)).reach(dreams, "bells")
    found = {row["address"] for row in rows(archive, "SELECT address FROM findings WHERE reached")}
    assert found == {"sleepedia.uni/bells", "bells.uni/permits"}
    assert [s["name"] for s in archive.sites(DREAMS) if s["host"] == "sleepedia.uni"] == ["Sleepedia"]


def test_what_breaks_a_law_does_not_join_the_world(archive, dreams):
    alone = "Clocks can be taken from a sleeper by the sleeper alone."
    oracle(archive, Reporter(finds({"host": "clocks", "site_name": "Clocks", "excerpt": alone}), wrong="sleeper alone")).reach(dreams, "bells")
    assert "clocks.uni" not in {site["host"] for site in archive.sites(DREAMS)}
    assert "bells.uni" in {site["host"] for site in archive.sites(DREAMS)}


def test_reaching_in_vain_can_be_tried_again(archive, dreams):
    with pytest.raises(ModelProblem):
        oracle(archive, Reporter(finds(*[{"excerpt": " "}] * 4))).reach(dreams, "bells")
    assert not archive.has_reached(DREAMS, "bells")


# Universes, history, HTTP

def test_universes_do_not_find_each_other(archive, dreams):
    other = discover(archive, place="U-20421")
    find = oracle(archive, FakeModel())
    find.reach(other, "marketplace")
    find.search(other, "marketplace")
    assert len(archive.sites(DREAMS)) == 5
    assert all(not a.endswith(".uni") for a in addresses(find.search(other, "sleep dream marketplace")))
    assert all(a.endswith((".uni", ".club")) for a in addresses(find.search(dreams, "mirror lantern marketplace notes")))
    assert not archive.has_reached(DREAMS, "marketplace")
    assert [s["query"] for s in archive.searches(DREAMS)] == ["mirror lantern marketplace notes"]


def test_searches_are_remembered(archive, dreams):
    find = oracle(archive).search
    for query in ("coffee", "coffee", "naps", "Coffee"):
        find(dreams, query)
    assert [s["query"] for s in archive.searches(DREAMS)] == ["Coffee", "naps"]
    assert rows(archive, "SELECT count(*) n FROM searches")[0]["n"] == 3


def test_over_http(archive, database_url):
    app = create_app(Settings(_env_file=None, database_url=database_url, prefetch_pages=0), FakeModel())
    with TestClient(app) as client:
        at = f"/universes/{DREAMS}"
        assert client.post(f"{at}/search", json={"query": "   "}).status_code == 422
        assert client.post("/universes/U-77777/search", json={"query": "x"}).status_code == 404
        answer = client.post(f"{at}/search", json={"query": "ferries"}).json()
        assert answer["results"] == [] and answer["reach"] == "now"
        app.state.keeper.level = "critical"  # then only if asked to
        assert client.post(f"{at}/search", json={"query": "ferries"}).json()["reach"] == "offer"
        further = client.post(f"{at}/search/further", json={"query": "ferries"}).json()
        assert further["reach"] == "done" and len(further["results"]) == 4
        assert client.post(f"{at}/search", json={"query": "site:sleepedia.uni"}).json()["reach"] == "never"
        assert [s["query"] for s in client.get(f"{at}/searches").json()] == ["site:sleepedia.uni", "ferries"]


# Word vectors

def test_the_table_is_read_from_disk(tmp_path):
    vocabulary = {"[UNK]": 0, "sleep": 1, "##ing": 2, "tide": 3}
    table = array("f", (float(row == column) for row in range(4) for column in range(SIZE))).tobytes()
    head = json.dumps({"__metadata__": {}, "embeddings": {"dtype": "F32", "shape": [4, SIZE], "data_offsets": [0, len(table)]}}).encode()
    (tmp_path / "model.safetensors").write_bytes(len(head).to_bytes(8, "little") + head + table)
    (tmp_path / "tokenizer.json").write_text(json.dumps({"model": {"vocab": vocabulary}}))
    found = Meaning(tmp_path)
    assert found.ready() and list(found.of("Sléeping")[:4]) == pytest.approx([0, .5 ** .5, .5 ** .5, 0])
    assert found.of("zebra") is None and found.of("") is None and found.of("tide zebra")[3] == 1
    assert Meaning(tmp_path / "no").of("tide") is None


def test_a_wrong_download_is_refused(tmp_path, monkeypatch):
    class Answer:
        def __enter__(self): return self
        def __exit__(self, *_): return None
        def raise_for_status(self): pass
        def iter_bytes(self): return [b"not it"]

    monkeypatch.setattr(meanings.httpx, "stream", lambda *_, **__: Answer())
    with pytest.raises(RuntimeError):
        meanings.fetch(tmp_path)
    assert not list(tmp_path.iterdir())
