"""Pages whose model wrote only the words: LOOM, the rules, editions and writing ahead."""
import re
import threading
import time

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from benchmarks.canon import cases, world
from engines.canon.recall import relevant
from engines.canon.rules import Rules, quantities
from engines.loom import theme as themes
from engines.loom.render import LAYOUTS, post_parts, weave
from engines.weaver.engine import Weaver, _whole
from models.drafts import Block, Detail, FirstPageContent, Link, PageContent, Verdict
from services.fake_model import FakeModel
from services.llm import Cancelled, cancel
from services.sanitize import clean_css, clean_html, read
from services.settings import Settings

WORLD = "U-00001"


def words(*lines, details=(), title="Terms", kind="text", **extra):
    shape = FirstPageContent if extra else PageContent
    blocks = [Block(kind=kind, heading="First", lines=[*lines, "A line.", "Another line."]),
              Block(kind="notice", heading="", lines=["Small print.", "Smaller print."]),
              Block(kind="table", heading="Hours", lines=["Day | Opens", "Monday | 20:00"]),
              Block(kind="posts", heading="Said", lines=["Ada | 03:10 | Still awake.", "Moth | 03:12 | Same."])]
    return shape(title=title, tagline="As agreed", blocks=blocks, details=[Detail(**d) for d in details], links=[
        Link(label="Fees", address="/fees"), Link(label="Sleepedia", address="sleepedia.uni"),
        Link(label="Vault", address="dreambank.uni/vault")], **extra)


class Writer:
    max_prompt_chars = None
    progress = {"stage": "weaver", "characters": 0}

    def __init__(self, *drafts):
        self.drafts, self.prompts, self.checked = list(drafts), [], []

    def status(self):
        return {"state": "ready"}

    loaded, unload, linger = FakeModel.loaded, FakeModel.unload, FakeModel.linger

    def ask(self, purpose, system, prompt, shape):
        if shape is Verdict:
            self.checked.append(prompt)
            return Verdict(conflicts=[]), "writer"
        self.prompts.append(prompt)
        return (self.drafts.pop(0) if self.drafts else words()), "writer"


def rows(archive, sql):
    with archive.pool.connection() as db:
        return db.execute(sql).fetchall()


# LOOM

@pytest.mark.parametrize("layout", LAYOUTS)
def test_every_layout_keeps_the_words_and_survives_the_sanitizer(layout):
    draft = words("Ask [the night desk](insomnia.club/desk) & <b>wait</b>.", "**Never** hum.")
    look = {"layout": layout, "palette": "tea", "type": "plain", "seed": 7, "nav": [["Fees", "dreambank.uni/fees"]]}
    html, css = weave("dreambank.uni/terms", "Bank", 2186, look, draft)
    assert (html, css) == weave("dreambank.uni/terms", "Bank", 2186, look, draft)
    clean = clean_html(html, "dreambank.uni/terms")
    links, text = read(clean)
    for word in ("Terms", "Bank", "the night desk", "Monday", "20:00", "Still awake.", "Never"):
        assert word in text
    assert "&lt;b&gt;" in clean and "<strong>Never</strong>" in clean
    assert {"insomnia.club/desk", "sleepedia.uni", "dreambank.uni/fees", "dreambank.uni"} <= set(links)
    assert clean_css(css) == css.strip()


def test_layouts_are_really_different():
    assert len({weave("a.uni", "A", 1, {"layout": n, "palette": "tea", "type": "plain", "seed": 1, "nav": []}, words())[0]
                for n in LAYOUTS}) == len(LAYOUTS) == 9


def test_authored_sites_get_the_look_they_ask_for():
    sites = world()[0]["genesis"]["sites"]
    looks = {s["host"]: themes.choose(s["host"], s["name"], s["description"], s["style_notes"]) for s in sites}
    assert {host: (look["layout"], look["palette"]) for host, look in looks.items()} == {
        "dreambank.uni": ("ledger", "oxblood"), "sleepedia.uni": ("reference", "slate"),
        "nightmarket.uni": ("stall", "sodium"), "dreamwatch.uni": ("broadsheet", "newsprint"),
        "insomnia.club": ("board", "phosphor")}


@pytest.mark.parametrize("name, colours", themes.PALETTES.items())
def test_colours_can_be_read(name, colours):
    def light(colour):
        parts = [int(colour[n:n + 2], 16) / 255 for n in (1, 3, 5)]
        r, g, b = (p / 12.92 if p <= 0.03928 else ((p + 0.055) / 1.055) ** 2.4 for p in parts)
        return 0.2126 * r + 0.7152 * g + 0.0722 * b

    def contrast(a, b):
        low, high = sorted((light(a), light(b)))
        return (high + 0.05) / (low + 0.05)

    ground, ink, accent, _, panel = colours
    for front, back in ((ink, ground), (ink, panel), (accent, ground), (accent, panel)):
        assert contrast(front, back) >= 4.5, (name, front, back)


# CANON

def test_rules_do_no_harm_on_the_benchmark():
    universe, facts = world()
    rules = Rules(universe, facts)
    kinds = [(conflict, rules.judge(claim).kind) for conflict, claim in cases("all")]
    assert len(kinds) >= 100
    settled = [(conflict, kind) for conflict, kind in kinds if kind != "unsure"]
    assert sum((kind == "conflict") != conflict for conflict, kind in settled) <= len(settled) * 0.1
    assert len(settled) >= len(kinds) / 2


def test_amounts():
    assert quantities("eleven nights, 4 million people, đ1,200 and 2.25 percent in 2131") == {
        "nights": ["11"], "people": ["4000000"], "money": ["1200"], "percent": ["2.25"], "year": ["2131"]}


def test_only_relevant_facts_are_found():
    statements = [fact["statement"] for fact in world()[1]]
    assert "nightmare" in relevant(statements, "nightmare disposal fee", 3)[0]
    assert relevant(statements, "xylophone", 3) == []


def test_model_is_asked_only_what_the_rules_cannot_settle(archive):
    model = Writer(words(details=[
        {"subject": "Lantern Street", "attribute": "opened", "value": "2151"},
        {"subject": "Odalys Venn", "attribute": "favourite dream", "value": "a slow train"},
        {"subject": "lull rate", "attribute": "current value", "value": "9 percent"}]))
    Weaver(archive, model, "content").visit(archive.universe(WORLD), "dreambank.uni")
    assert len(model.checked) == 1
    asked = re.search(r"<claims>(.*)</claims>", model.checked[0], re.S)[1]
    assert "Odalys" in asked and "Lantern" not in asked and "lull" not in asked
    kept = {r["statement"] for r in rows(archive, "SELECT statement FROM facts WHERE page_id IS NOT NULL")}
    assert kept == {"Lantern Street: opened 2151.", "Odalys Venn: favourite dream a slow train."}


def test_contradictions_are_cut_from_the_page_without_another_draft(archive):
    model = Writer(words("The cat is called Marrow.", "Odalys Venn said hello this morning.", "We also accept gold coins."))
    page, _ = Weaver(archive, model, "content").visit(archive.universe(WORLD), "dreambank.uni")
    assert "Marrow" in page["html"] and "hello" not in page["html"] and "gold" not in page["html"]
    assert len(model.prompts) == 1


def test_a_new_site_keeps_the_look_and_menu_of_its_first_page(archive):
    model = Writer(words(site_name="Moth Hotel", site_description="A hotel.", site_kind="venue"), words(title="Rooms"))
    weaver, universe = Weaver(archive, model, "content"), archive.universe(WORLD)
    first, _ = weaver.visit(universe, "moth.uni")
    second, _ = weaver.visit(universe, "moth.uni/rooms", "moth.uni")
    assert first["site_theme"] == second["site_theme"] and first["site_theme"]["layout"] == "placard"
    assert first["css"] == second["css"]
    assert "Moth Hotel" in second["html"]


# Editions

def test_editions_never_lose_a_page_or_a_fact(archive):
    model = Writer(words("Old words.", details=[{"subject": "Marrow", "attribute": "owner", "value": "Ada"}]),
                   words("New words.", details=[{"subject": "Marrow", "attribute": "owner", "value": "Teodor"},
                                               {"subject": "Marrow", "attribute": "age", "value": "9"}]))
    weaver, universe = Weaver(archive, model, "content"), archive.universe(WORLD)
    first, _ = weaver.visit(universe, "dreambank.uni")
    second = weaver.rewrite(universe, "dreambank.uni", 1)
    assert "New words." in second["html"] and second["edition"] == 2
    assert "Still true: Marrow: owner Ada." in model.prompts[1]
    assert weaver.rewrite(universe, "dreambank.uni", 1)["edition"] == 2  # asked again: nothing new
    facts = {r["statement"] for r in rows(archive, "SELECT statement FROM facts WHERE page_id IS NOT NULL")}
    assert "Marrow: owner Ada." in facts and "Marrow: owner Teodor." not in facts
    assert archive.show_edition(WORLD, first["id"], 1)
    shown = archive.page(WORLD, "dreambank.uni")
    assert shown["html"] == first["html"] and shown["edition"] == 1
    assert facts == {r["statement"] for r in rows(archive, "SELECT statement FROM facts WHERE page_id IS NOT NULL")}
    assert weaver.rewrite(universe, "dreambank.uni", 1)["edition"] == 3
    assert [e["edition"] for e in archive.editions(first["id"])] == [3, 2, 1]
    assert not archive.show_edition(WORLD, first["id"], 99)


def test_editions_over_http(archive, database_url):
    settings = Settings(_env_file=None, database_url=database_url, prefetch_pages=0)
    with TestClient(create_app(settings, Writer())) as http:
        path = f"/universes/{WORLD}/editions"
        assert http.post(path, json={"address": "dreambank.uni", "edition": 1}).status_code == 404
        http.post(f"/universes/{WORLD}/visit", json={"address": "dreambank.uni"})
        assert http.post(path, json={"address": "dreambank.uni", "edition": 1}).json()["edition"] == 2
        assert http.post(path + "/show", json={"address": "dreambank.uni", "edition": 1}).json()["edition"] == 1
        assert [e["edition"] for e in http.get(path, params={"address": "dreambank.uni"}).json()] == [2, 1]


# Writing ahead

def until(check):
    end = time.monotonic() + 10
    while not check():
        assert time.monotonic() < end, "took too long"
        time.sleep(0.05)


def browse(database_url, model, **options):
    return TestClient(create_app(Settings(_env_file=None, database_url=database_url, prefetch_delay_seconds=0,
                                          **options), model))


def test_likely_pages_are_ready_but_not_yet_part_of_the_world(archive, database_url):
    detail = [{"subject": "Marrow", "attribute": "owner", "value": "Ada"}]
    model = Writer(words(), words("Prepared.", details=detail), words("Prepared.", details=detail))
    with browse(database_url, model) as http:
        def go(address):
            return http.post(f"/universes/{WORLD}/visit", json={"address": address}).json()

        go("dreambank.uni")
        until(lambda: len(rows(archive, "SELECT 1 FROM drafts")) == 2)
        assert not rows(archive, "SELECT 1 FROM facts WHERE page_id IS NOT NULL")
        assert len(rows(archive, "SELECT 1 FROM pages")) == len(archive.history(WORLD)) == 1
        drafted = rows(archive, "SELECT address FROM drafts ORDER BY address")[0]["address"]
        written = len(model.prompts)
        found = go(drafted)
        assert found["discovered"] and "Prepared." in found["html"]
        assert len(model.prompts) == written
        assert not archive.draft(WORLD, drafted)
        assert rows(archive, "SELECT statement FROM facts WHERE page_id IS NOT NULL") == [{"statement": "Marrow: owner Ada."}]


def test_a_reader_interrupts_writing_ahead(archive, database_url):
    class Interruptible(Writer):
        guessing, stopped = threading.Event(), []

        def ask(self, purpose, system, prompt, shape):
            wanted = cancel.get()
            if wanted is not None:
                self.guessing.set()
                if not self.stopped:
                    assert wanted.wait(10)
                    self.stopped.append(prompt)
                    raise Cancelled
            return super().ask(purpose, system, prompt, shape)

    model = Interruptible()
    with browse(database_url, model, prefetch_pages=1) as http:
        go = lambda address: http.post(f"/universes/{WORLD}/visit", json={"address": address})  # noqa: E731
        go("dreambank.uni")
        assert model.guessing.wait(10)
        started = time.monotonic()
        assert go("nightmarket.uni/lost").status_code == 200
        assert time.monotonic() - started < 5 and model.stopped


def test_a_hint_goes_first_and_prefetching_can_be_off(archive, database_url):
    with browse(database_url, Writer(), prefetch_pages=1) as http:
        http.post(f"/universes/{WORLD}/expect", json={"address": "nightmarket.uni/rare"})
        until(lambda: archive.draft(WORLD, "nightmarket.uni/rare"))
    with browse(database_url, Writer(), prefetch_pages=0) as http:
        http.post(f"/universes/{WORLD}/expect", json={"address": "nightmarket.uni/other"})
        http.post(f"/universes/{WORLD}/visit", json={"address": "dreambank.uni"})
        time.sleep(0.3)
        assert len(rows(archive, "SELECT 1 FROM drafts")) == 1


def test_a_draft_the_world_has_overtaken_is_written_again(archive):
    model = Writer(words("Prepared."), words("Fresh."))
    weaver, universe = Weaver(archive, model, "content"), archive.universe(WORLD)
    weaver.prepare(universe, "dreambank.uni")
    draft = archive.draft(WORLD, "dreambank.uni")
    draft["html"] += "<p>Odalys Venn said hello.</p>"
    with archive.pool.connection() as db:
        db.execute("DELETE FROM drafts")
    archive.save_draft(WORLD, "dreambank.uni", draft)
    assert "Fresh." in weaver.visit(universe, "dreambank.uni")[0]["html"]


def test_stand_in_model_still_fits_every_shape():
    assert FakeModel().ask("weaver", "", "<address>a.uni</address>", PageContent)[0].title


def test_rules_let_true_sentences_be():
    universe, facts = world()
    rules = Rules(universe, facts)
    for fine in ("You can’t make synthetic dreams, so all dreams come from sleepers.",
                 "Imre Halloway extracted the first dream in 2094.", "Odalys Venn's nurses said nothing.",
                 "The Bureau of Nightmare Disposal opened a second barge in 2160 for đ90000."):
        assert rules.contradicted(fine) is None, fine
    for wrong in ("Odalys Venn said hello this morning.", "The lull rate is 9 percent.", "Pay in cash or by coin."):
        assert rules.contradicted(wrong), wrong


def test_sleepers_do_not_post_and_names_become_links(archive):
    model = Writer(words("Ada: Ask at Sleepedia.", "Odalys Venn: I cannot sleep either.", kind="posts"))
    page, _ = Weaver(archive, model, "content").visit(archive.universe(WORLD), "insomnia.club")
    assert "cannot sleep either" not in page["html"]
    assert 'Ask at <a href="elsewhere://sleepedia.uni">Sleepedia</a>.' in page["html"]


@pytest.mark.parametrize("line, parts", [
    ("Ada | 03:10 | Still awake.", ("Ada", "03:10", "Still awake.")),
    ("Ada (03:10)\nStill awake.", ("Ada", "03:10", "Still awake.")),
    ("Ada: Still awake.", ("Ada", "", "Still awake.")),
    ("Still awake.", ("", "", "Still awake.")),
])
def test_the_ways_models_write_replies(line, parts):
    assert post_parts(line) == parts


def test_lines_cut_off_by_the_limit_end_properly():
    whole = "One whole sentence. " * 19
    assert _whole(["Short and unfinished", "next line"]) == ["Short and unfinished", "next line"]
    assert _whole([whole + "It takes a second person", "awake, to do it. Then rest.", "And so on."]) == [
        whole.strip(), "Then rest.", "And so on."]
    assert _whole(["word " * 80 + "unfin"])[0].endswith("word…")


def test_prices_are_written_the_way_the_world_writes_them(archive):
    page, _ = Weaver(archive, Writer(words("Bread is 3.00 đ and a bed is đ 30.")), "content").visit(
        archive.universe(WORLD), "dreambank.uni")
    assert "Bread is đ3 and a bed is đ30." in page["html"]


def test_a_page_named_after_its_site_is_headed_by_its_tagline():
    look = {"layout": "ledger", "palette": "tea", "type": "plain", "seed": 1, "nav": []}
    assert "<h1>As agreed</h1>" in weave("a.uni", "Moth Bank", 1, look, words(title="Moth Bank"))[0]
