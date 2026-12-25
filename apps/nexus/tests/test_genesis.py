"""Finding universes: coordinates, looks, stages, inspection, and what happens when it is interrupted."""
import contextlib
import copy
import re
import threading
import time

import psycopg
import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from engines.canon.rules import Rules
from engines.genesis import survey
from engines.genesis.coordinates import CHANGES, REAL_ENDINGS, THINGS, anomaly, locate, seed_of
from engines.genesis.engine import Genesis, Silent
from engines.genesis.identity import contrast, identity
from engines.weaver import prompts
from engines.weaver.engine import Weaver
from models.worlds import LINE, Breaches, Ground, Inspection, Order, Past, Wires
from services.fake_model import WORLD, FakeModel, in_time
from services.llm import ModelProblem
from services.settings import Settings
from tests.test_words import Writer, rows, until, words

DREAMS = "U-00001"


def seeker(archive, model=None) -> Genesis:
    genesis = Genesis(archive, model or FakeModel(), contextlib.nullcontext)
    genesis._begin = lambda signal: None  # tests call `find` themselves
    return genesis


def discover(archive, wish="", place=None, model=None) -> dict:
    genesis = seeker(archive, model)
    return archive.universe(genesis.find(genesis.seek(wish, place)))


class Changed(FakeModel):
    """The stand-in, with some of its answers replaced. A list gives a different answer each time."""

    def __init__(self, answers):
        self.answers, self.asked = answers, []

    def ask(self, purpose, system, prompt, shape):
        self.asked.append((shape, prompt))
        if shape in self.answers:
            answer = self.answers[shape]
            answer = answer.pop(0) if isinstance(answer, list) else answer
            return shape.model_validate({**in_time(shape, prompt), **answer}), "changed"
        return super().ask(purpose, system, prompt, shape)


# Coordinates and looks

def test_a_place_is_always_the_same_place():
    assert locate(seed_of("U-20417")) == locate(seed_of("U-20417"))
    assert identity(seed_of("U-20417")) == identity(seed_of("U-20417"))
    assert seed_of("U-20417") != seed_of("U-20418") != seed_of("U-20417", "rain")


def test_places_are_different_from_each_other():
    places = [locate(seed_of(f"U-{n:05}")) for n in range(300)]
    assert len({place["anomaly"] for place in places}) > 200
    assert len({tuple(place["people"]) for place in places}) == 300
    assert len({identity(seed_of(f"U-{n:05}"))["sigil"] for n in range(300)}) == 300
    for place in places:
        assert place["ending"] not in REAL_ENDINGS and re.fullmatch("[a-z]{3,5}", place["ending"])


def test_anomalies_are_grammatical():
    assert anomaly("fog", "{} have been on strike for eleven years") == "fog has been on strike for eleven years"
    assert anomaly("maps", CHANGES[6]) == "maps are the only evidence a court will accept"
    for thing in THINGS:
        for change in CHANGES:
            assert thing in anomaly(thing, change)


@pytest.mark.parametrize("number", range(0, 100000, 1733))
def test_every_universe_can_be_read(number):
    for ground, ink, accent, _, panel in identity(seed_of(f"U-{number:05}"))["palettes"]:
        assert contrast(ink, ground) >= 7 and contrast(ink, panel) >= 7
        assert contrast(accent, ground) >= 4.5 and contrast(accent, panel) >= 4.5


# Stages

def test_a_found_universe_is_whole(archive):
    found = discover(archive, "somewhere with shy lamps")
    genesis = found["genesis"]
    assert found["id"] != DREAMS and found["seed"] == seed_of(found["id"], "somewhere with shy lamps")
    for part in ("premise", "laws", "institutions", "people", "history", "voice", "style", "peoples", "technology",
                 "customs", "government", "economy", "identity", "checks"):
        assert genesis[part], part
    facts = {fact["statement"] for fact in archive.founding_facts(found["id"])}
    assert len(facts) >= 20 and "Lampwater is the capital of Placeholder Reach." in facts
    assert f"In {found['year'] - 12}: Mirrors began to be taxed after the glare riots." in facts
    hosts = [site["host"] for site in archive.sites(found["id"])]
    assert len(hosts) == 5 and found["entry_address"] == hosts[0]
    assert {host.partition(".")[2] for host in hosts} == {locate(found["seed"])["ending"]}


def test_nothing_is_written_that_was_not_asked_for(archive):
    found = discover(archive)
    for table in ("pages", "drafts", "visits"):
        assert not rows(archive, f"SELECT 1 FROM {table} WHERE universe_id = '{found['id']}'")


def test_the_model_is_told_the_wish_or_the_anomaly_but_not_both(archive):
    asked, blind = Changed({}), Changed({})
    discover(archive, "a country run by cats", model=asked)
    found = discover(archive, place="U-20417", model=blind)
    assert "a country run by cats" in asked.asked[0][1]
    assert locate(found["seed"])["anomaly"] in blind.asked[0][1] and "seeker" not in blind.asked[0][1]


def test_two_searches_for_the_same_thing_find_different_places(archive):
    first, second = discover(archive, "rain"), discover(archive, "rain")
    assert first["id"] != second["id"] and first["seed"] != second["seed"]
    assert first["name"] != second["name"]  # though the stand-in model gave both the same one
    assert first["genesis"]["identity"] != second["genesis"]["identity"]


def test_a_stage_that_fails_is_asked_again_with_the_reason(archive):
    model = Changed({Past: [{"events": WORLD[Past]["events"][:1] * 5}, {}]})
    discover(archive, place="U-20418", model=model)
    asked = [prompt for shape, prompt in model.asked if shape is Past]
    assert len(asked) == 2 and "Last time: Give at least five events" in asked[1]


def test_a_world_that_never_holds_together_is_not_opened(archive):
    genesis = seeker(archive, Changed({Ground: {"nature": ["Up is down.", "Up is down."], "society": ["No.", "No.", "No."]}}))
    signal = genesis.seek("nonsense")
    with pytest.raises(ModelProblem):
        genesis.find(signal)
    assert not archive.universe(signal["universe_id"])


def test_history_is_put_in_order():
    place = locate(1)
    place["year"] = 1300
    past = {"events": [{"year": 1500, "event": "The future."}, {"year": 1290, "event": "In 1290, the bridge fell down"},
                       {"year": 1100, "event": "Two rivers changed places overnight."},
                       {"year": 1295, "event": "The bridge fell down."}, {"year": 1200, "event": "x" * 100 + ", " + "word " * 40},
                       {"year": 1280, "event": "Bells were outlawed by a deaf senate."}],
            "people": [{"name": "Ada Weir", "role": "Bell ringer who died in 1281", "died": 0},
                       {"name": "Una Crake", "role": "Pilot", "died": 9999}, {"name": "Kit Oakes", "role": "Clerk", "died": 0}]}
    found = {"order": {**WORLD[Order], "symbol": "§"}}
    assert survey.check_past(past, place, found, []) == []
    assert [event["year"] for event in past["events"]] == [1100, 1200, 1280, 1290]
    assert past["events"][-1]["event"] == "the bridge fell down."
    died = {person["name"]: person["died"] for person in past["people"]}
    assert died == {"Hester Vane": 0, "Ada Weir": 1281, "Una Crake": 0, "Kit Oakes": 0}


def test_sentences_cut_off_by_the_limit_are_finished():
    cut = ("The council met on the ice every winter, and measured it with care, " * 4)[:LINE]
    assert survey._sentence(cut).endswith(".") and len(survey._sentence(cut)) < LINE
    assert survey._sentence("A short one") == "A short one."


def test_addresses_are_made_safe():
    answer = {"sites": [{**WORLD[Wires]["sites"][0], "name": name, "host": host} for name, host in (
        ("One", "https://One.com/x"), ("Two", "two words"), ("Three", "one"), ("Four", "<b>"), ("Five", "five"), ("Six", "six"))]}
    survey.check_wires(answer, locate(1), {}, [])
    ending = locate(1)["ending"]
    assert [site["host"] for site in answer["sites"]] == [f"{host}.{ending}" for host in ("one", "two-words", "b", "five", "six")]


def test_inspection_removes_what_is_doubted_both_ways(archive):
    class Doubtful(FakeModel):
        def ask(self, purpose, system, prompt, shape):
            if shape is Inspection:
                lines = re.findall(r"^(\d+)\. (.*)$", prompt, re.M)
                return Inspection(checks=[{"n": int(n), "agrees": "Knocking" not in line and not (
                    "glare" in line and len(lines) > 2)} for n, line in lines]), "doubtful"
            if shape is Breaches:
                return Breaches(checks=[{"n": int(n), "breaks": "Knocking" in line} for n, line in re.findall(r"^(\d+)\. (.*)$", prompt, re.M)]), "doubtful"
            return super().ask(purpose, system, prompt, shape)

    found = discover(archive, model=Doubtful())
    facts = " ".join(fact["statement"] for fact in archive.founding_facts(found["id"]))
    assert "Knocking twice" not in facts and not any("Knocking" in line for line in found["genesis"]["customs"])
    assert "glare riots" in facts  # two different answers, so asked about again and cleared


def test_a_history_that_falls_apart_is_asked_for_once_more(archive):
    class Strict(Changed):
        def ask(self, purpose, system, prompt, shape):
            if shape in (Inspection, Breaches):
                lines = re.findall(r"^(\d+)\. (.*)$", prompt, re.M)
                strict = sum(asked is Past for asked, _ in self.asked) < 2
                wrong = [strict and line.startswith("In ") for _, line in lines]
                return shape(checks=[{"n": n, "agrees": not out, "breaks": out} for n, out in enumerate(wrong)]), "s"
            return super().ask(purpose, system, prompt, shape)

    model = Strict({})
    found = discover(archive, model=model)
    past = [prompt for shape, prompt in model.asked if shape is Past]
    assert len(past) == 2 and "could not have happened" in past[1]
    assert len(found["genesis"]["history"]) == 5


def test_nobody_outlives_their_life():
    place = {**locate(1), "year": 1300}
    past = {**copy.deepcopy(WORLD[Past]), "events": WORLD[Past]["events"] + [
        {"year": 1100, "event": "Hester Vane founded the bench."}, {"year": 1290, "event": "Hester Vane took the chair."},
        {"year": 1270, "event": "Tobias Crake opened a pub."}]}
    survey.check_past(past, place, {"order": {**WORLD[Order], "symbol": "§"}}, [])
    told = " ".join(event["event"] for event in past["events"])
    assert "took the chair" in told and "founded the bench" not in told and "opened a pub" not in told


# Living in it

def test_weaver_and_canon_work_in_a_found_universe(archive):
    found = discover(archive, place="U-20419")
    system = prompts.words_system(found)
    assert "A lamp burns longer when nobody looks at it." in system and "Dream" not in system
    model = Writer()
    page, _ = Weaver(archive, model, "content").visit(found, found["entry_address"])
    assert f"written with {locate(found['seed'])['sign']} before the number" in model.prompts[0]
    look = page["site_theme"]
    assert look["layout"] == "bureau" and list(look["colours"]) in [list(p) for p in found["genesis"]["identity"]["palettes"]]
    assert look["colours"][0] in page["css"] and "border-image" in page["css"]
    rules = Rules(found, archive.founding_facts(found["id"]))
    assert rules.contradicted("Tobias Crake runs the night watch today.") == f"Tobias Crake died in {found['year'] - 40}."
    assert not rules.contradicted("Tobias Crake saw the first shy lamp.")
    sign = locate(found["seed"])["sign"]
    assert rules.contradicted("Hester Vane is awake.") is None
    assert rules.contradicted(f"Loaf of bread, usual price: {sign}90.") is None  # only a sentence about it counts


def test_universes_do_not_touch_each_other(archive):
    before = rows(archive, f"SELECT md5(string_agg(f::text, '|' ORDER BY id)) h FROM facts f WHERE universe_id = '{DREAMS}'")
    found = discover(archive, place="U-20420")
    new = dict(site_name="Shared", site_description="A site.", site_kind="shop")
    weaver = Weaver(archive, Writer(words(**new), words(**new)), "content")
    here, there = weaver.visit(found, "shared.uni")[0], weaver.visit(archive.universe(DREAMS), "shared.uni")[0]
    assert here["id"] != there["id"]
    assert len(archive.history(DREAMS)) == len(archive.history(found["id"])) == 1
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        rows(archive, f"INSERT INTO visits (universe_id, page_id) VALUES ('{DREAMS}', {here['id']}) RETURNING id")
    with pytest.raises(psycopg.errors.ForeignKeyViolation):
        rows(archive, f"INSERT INTO facts (universe_id, subject, attribute, value, statement, page_id) "
                      f"VALUES ('{DREAMS}', 'a', 'b', 'c', 'd', {here['id']}) RETURNING id")
    assert before == rows(archive, f"SELECT md5(string_agg(f::text, '|' ORDER BY id)) h FROM facts f "
                                   f"WHERE universe_id = '{DREAMS}'")


def test_reserved_and_charted_places_are_silent(archive):
    for place in ("U-00000", DREAMS):
        with pytest.raises(Silent):
            seeker(archive).seek("", place)


# Over HTTP, in the background

def app(database_url, model=None):
    return TestClient(create_app(Settings(_env_file=None, database_url=database_url, prefetch_pages=0), model or FakeModel()))


def test_finding_over_http(archive, database_url):
    with app(database_url) as http:
        signal = http.post("/signals", json={"wish": "shy lamps"}).json()
        assert signal["state"] in ("seeking", "found") and signal["stages"][-1] == "inspection"
        until(lambda: http.get(f"/signals/{signal['id']}").json()["state"] == "found")
        heard = http.get(f"/signals/{signal['id']}").json()
        assert len(heard["readings"]) >= 6 and not any("Placeholder Reach" in line for line in heard["readings"])
        charted = {u["id"]: u for u in http.get("/universes").json()}
        assert set(charted) == {DREAMS, signal["universe_id"]}
        assert charted[DREAMS]["identity"] is None and charted[signal["universe_id"]]["identity"]["sigil"]
        detail = http.get(f"/universes/{signal['universe_id']}").json()
        page = http.post(f"/universes/{detail['id']}/visit", json={"address": detail["entry_address"]})
        assert page.json()["discovered"]
        assert http.post("/signals", json={"universe_id": "U-00000"}).json()["code"] == "silent"
        assert http.post("/signals", json={"universe_id": "elsewhere"}).status_code == 422
        assert http.post("/signals", json={"wish": "x" * 501}).status_code == 422


class Pausing(FakeModel):
    """Stops at a stage until told to go on."""

    def __init__(self, at):
        self.at, self.reached, self.go, self.asked = at, threading.Event(), threading.Event(), []

    def ask(self, purpose, system, prompt, shape):
        self.asked.append(shape)
        if shape is self.at and not self.go.is_set():
            self.reached.set()
            assert self.go.wait(15)
        return super().ask(purpose, system, prompt, shape)


def test_a_reader_waits_for_a_stage_and_not_for_a_universe(archive, database_url):
    model = Pausing(Order)
    with app(database_url, model) as http:
        signal = http.post("/signals", json={}).json()
        assert model.reached.wait(10)
        assert http.get(f"/signals/{signal['id']}").json()["done"] == ["ground"]
        order = []
        real_ask = model.ask
        model.ask = lambda purpose, *rest: (order.append(purpose), real_ask(purpose, *rest))[1]
        visit = threading.Thread(target=lambda: http.post(f"/universes/{DREAMS}/visit", json={"address": "dreambank.uni"}))
        visit.start()
        time.sleep(0.3)
        model.go.set()
        visit.join(15)
        until(lambda: http.get(f"/signals/{signal['id']}").json()["state"] == "found")
        assert "weaver" in order


def test_letting_go_leaves_nothing(archive, database_url):
    model = Pausing(Past)
    with app(database_url, model) as http:
        signal = http.post("/signals", json={"wish": "secret"}).json()
        assert model.reached.wait(10)
        assert http.post(f"/signals/{signal['id']}/release").json()["state"] == "released"
        model.go.set()
        time.sleep(0.5)
        assert Wires not in model.asked
        assert http.get(f"/signals/{signal['id']}").json()["readings"] == []
        assert len(http.get("/universes").json()) == 1 and http.get("/signals").json() == []


def test_looking_goes_on_after_a_restart(archive, database_url):
    first = Pausing(Past)
    with app(database_url, first) as http:
        signal = http.post("/signals", json={"wish": "shy lamps"}).json()
        assert first.reached.wait(10)
    first.go.set()
    second = Changed({})
    with app(database_url, second) as http:
        until(lambda: http.get(f"/signals/{signal['id']}").json()["state"] == "found")
    assert Ground not in [shape for shape, _ in second.asked]  # what was found was kept
    assert archive.universe(signal["universe_id"])


def test_a_lost_signal_says_why(archive, database_url):
    class Offline(FakeModel):
        def ask(self, *_):
            raise ModelProblem("offline", "Could not reach Ollama.")

    with app(database_url, Offline()) as http:
        signal = http.post("/signals", json={}).json()
        until(lambda: http.get(f"/signals/{signal['id']}").json()["state"] == "lost")
        assert http.get(f"/signals/{signal['id']}").json()["problem"] == "Could not reach Ollama."


def test_stages_do_not_change_the_stand_in_world():
    before = copy.deepcopy(WORLD)
    place = {**locate(5), "year": 1300}
    found = {}
    for stage, (shape, _, check) in survey.STAGES.items():
        found[stage] = shape.model_validate(WORLD[shape]).model_dump()
        assert check(found[stage], place, found, []) == []
    assert WORLD == before
