"""What lies between universes: that every mystery can be solved, that nothing leaks, and that nothing is lost."""
import copy
import hashlib
import json
import re
import time
from pathlib import Path

import psycopg
import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from benchmarks import visitor
from engines.anomaly import graph, mystery, puzzles
from engines.anomaly.engine import Anomaly, insert, objection, parallel
from engines.chronos.world import Dice
from engines.genesis.coordinates import seed_of
from engines.genesis.identity import identity
from models.dressing import Dressing
from services.fake_model import FakeModel
from services.settings import Settings
from tests.test_genesis import seeker
from tests.test_oracle import Topics
from tests.test_words import rows

DREAMS = "U-00001"
FOUND = [row for row in json.loads((Path(__file__).parents[1] / "benchmarks/results/genesis.json").read_text(encoding="utf-8")) if "genesis" in row]
SEED = 11


def settle(archive, count: int, start: int = 0) -> list[dict]:
    """Universes that GENESIS once found, put into the archive as they were."""
    out = []
    for n, row in enumerate(FOUND[start:start + count], start):
        genesis = copy.deepcopy(row["genesis"])
        facts = [(p["name"], "known as", p["role"], f"{p['name']}: {p['role']}.") for p in genesis["people"]]
        archive.add_universe({"id": row["universe"], "name": row["name"], "tagline": "", "year": row["year"], "seed": 1000 + n, "stability": .5,
                              "entry_address": f"records.w{n}x", "genesis": genesis},
                             [{"host": f"{word}.w{n}x", "name": f"{word.capitalize()} of {row['name']}", "description": f"The {word}.", "style_notes": kind}
                              for word, kind in (("records", "office."), ("gazette", "news."), ("market", "market."), ("forum", "forum."), ("museum", "venue."))],
                             facts, "test")
        out.append(archive.universe(row["universe"]))
    return out


def anomaly(archive, model=None, seed=SEED):
    return Anomaly(archive, model or FakeModel(), Topics(), seed)


@pytest.fixture
def worlds(archive):
    """Ten open universes, and what lies between them."""
    one = anomaly(archive)
    for universe in settle(archive, 10):
        one.join(universe)
    return one


# Logic

@pytest.mark.parametrize("seed", range(15))
def test_puzzles_have_one_answer_and_say_no_more_than_they_need(seed):
    dice = Dice(seed)
    case = tuple(tuple(puzzles.shuffled(dice, range(4), what)) for what in "ab")
    row, digits = tuple(puzzles.shuffled(dice, range(4), "row")), tuple(dice.roll(10, "digit", n) for n in range(5))
    for kind, space, true, ask in (("whose", lambda: puzzles.everybody(4), case, lambda one: one[1].index(2)),
                                   ("order", lambda: puzzles.orders(4), row, lambda one: one.index(3)), ("figures", lambda: None, digits, lambda one: one)):
        said = puzzles.settle(dice, kind, space, true, kind, ask, 2, 7)
        assert all(puzzles.holds(one, true) for one in said)
        assert puzzles.answers(space(), said, ask) == {ask(true)}
        for without in said:
            if without[0] != "sum":
                assert puzzles.answers(space(), [one for one in said if one is not without], ask) != {ask(true)}


def test_a_known_sum_is_a_shortcut_and_not_another_answer():
    digits = (2, 9, 4, 6, 0)
    said = [["sum", 21], ["double", 2, 0], ["pair", 0, 3, 8]]
    slow = [case for case in puzzles.figures() if all(puzzles.holds(one, case) for one in said)]
    assert sorted(puzzles.left(None, said)) == sorted(slow) and digits in slow


def test_words_and_meaning_belong_together():
    names = {"people": ["Ann", "Bo", "Cy", "Di"], "traits": (["a", "b", "c", "d"], ["w", "x", "y", "z"]), "things": ["P", "Q", "R", "S"]}
    every = [*puzzles.true_of(((0, 1, 2, 3), (3, 2, 1, 0)), "whose"), *puzzles.true_of((0, 1, 2, 3), "order"), *puzzles.true_of((4, 2, 2, 9, 0), "figures")]
    assert len({puzzles.say(one, names) for one in every}) == len(every)  # no two constraints read the same


def test_things_that_wait_for_each_other():
    assert graph.in_order({0: [], 1: [0], 2: [0, 1]}) == [0, 1, 2]
    assert graph.in_order({0: [2], 1: [0], 2: [1]}) is None and graph.in_order({0: [0]}) is None and graph.in_order({0: [7]}) is None


# Every mystery

def made_of(count: int, start: int = 1) -> list[tuple[dict, dict]]:
    faces = []
    for n, row in enumerate(FOUND):
        g = row["genesis"]
        faces.append({"id": row["universe"], "seed": n, "people": [p["name"] for p in g["people"]], "sites": [f"{w}.w{n}x" for w in ("a", "b", "c", "d")],
                      "institutions": [i["name"] for i in g["institutions"]], "laws": " ".join(g["laws"])})
    out = []
    for number in range(start, start + count):
        some = puzzles.shuffled(Dice(number), [face for face in faces if mystery.eligible(face)], "some")[:2 + number % 2]
        if made := mystery.compose(5, number, some, lambda _: False):
            out.append((made, {face["id"]: face for face in some}))
    return out


def test_every_mystery_can_be_solved_by_somebody_who_only_reads():
    many = made_of(60)
    assert len(many) == 60
    for made, faces in many:
        assert mystery.flaws(made, faces) == []
        found, drawn = mystery.explore(made)
        assert sorted(found) == list(range(len(made["clues"]))) and drawn == 3
        assert 8 <= len(found) <= 15 and made["hidden"] not in json.dumps([mystery.told(clue) for clue in made["clues"]])
    assert {clue["channel"] for made, _ in many for clue in made["clues"]} == set(mystery.CHANNELS)
    assert len({made["thing"] for made, _ in many}) > 10 and len({made["hidden"] for made, _ in many}) == 60


def test_mysteries_are_the_same_on_every_computer():
    """If this fails, mysteries that are in somebody's archive could no longer be worked out again. They would stay as they are."""
    many = json.dumps([made for made, _ in made_of(12)], sort_keys=True)
    assert hashlib.sha256(many.encode()).hexdigest()[:16] == "b900267f1720a8c1"


def broken(how) -> list[str]:
    made, faces = made_of(1, 3)[0]
    made = copy.deepcopy(made)
    how(made)
    return mystery.flaws(made, faces)


@pytest.mark.parametrize("how, flaw", [
    (lambda m: m["clues"][0].update(needs=[1]), "wait for each other"), (lambda m: m["clues"][1].update(universe="U-55555"), "in no universe"),
    (lambda m: m["clues"][1].update(channel="page", host="nowhere.xyz"), "nowhere"), (lambda m: m["clues"][1].update(channel="page", host=None), "nowhere"),
    (lambda m: m["clues"].pop(), "one answer"), (lambda m: m["clues"][1].update(said="Nothing."), "does not say"),
    (lambda m: m["clues"][0].update(leads=[]), "stuck"), (lambda m: m["stages"][0].update(answer="Nobody"), "one answer"),
    (lambda m: m["clues"][-1].update(after=0), "out of turn"), (lambda m: m["clues"][-1].update(needs=[0]), "out of turn"),
    (lambda m: m["clues"][0]["leads"].append(m["hidden"]), "not hidden"), (lambda m: m.update(hidden="U-1"), "not hidden"),
])
def test_flawed_mysteries_are_noticed(how, flaw):
    assert any(flaw in one for one in broken(how)), broken(how)


def test_universes_that_cannot_carry_a_mystery_are_left_alone():
    _, faces = made_of(1)[0]
    a, b = list(faces.values())[:2]
    assert mystery.compose(1, 1, [a], lambda _: False) is None
    assert mystery.compose(1, 1, [a, {**b, "people": b["people"][:2]}], lambda _: False) is None
    assert mystery.compose(1, 1, [a, b], lambda _: True) is None  # nowhere left to hide
    assert mystery.compose(1, 1, [a, b], lambda _: False, lambda *_: False) is None  # nothing may be said of anybody


def test_nothing_is_said_that_canon_denies():
    made, faces = made_of(1)[0]
    refused = made["stages"][0]["traits"][0][0]
    again = mystery.compose(5, made["number"], list(faces.values()), lambda _: False, lambda _, said: refused not in said)
    assert again and all(refused not in clue["said"] for clue in again["clues"])


# The graph

def nodes(count, multiverse=3):
    return [{"id": f"U-{n:05}", "seed": n * 7919, "thin": graph.thin(n * 7919, multiverse)} for n in range(2, count + 2)]


def test_the_same_universes_make_the_same_multiverse():
    some = nodes(300)
    def grow():
        return [pair for n, node in enumerate(some) for pair in graph.touches(node, some[:n], 3)]  # noqa: E306
    edges, around = grow(), graph.neighbours(grow())
    assert edges == grow() and len(set(edges)) == len(edges) and all(a < b for a, b in edges)
    assert edges[:50] == [pair for n, node in enumerate(some[:80]) for pair in graph.touches(node, some[:n], 3)][:50]  # nothing moves when others come
    thin = {node["id"] for node in some if node["thin"]}
    assert set(around) == thin and 0.6 < len(thin) / 300 < 0.8  # some universes are only themselves
    assert graph.clusters(around) == [sorted(thin)] and 1 < 2 * len(edges) / len(thin) < 4


def test_routes_are_shortest():
    around = graph.neighbours([("a", "b"), ("b", "c"), ("c", "d"), ("a", "e"), ("e", "d"), ("x", "y")])
    assert graph.route(around, "a", "d") == ["a", "e", "d"] and graph.route(around, "a", "a") == ["a"]
    assert graph.route(around, "a", "x") is None and graph.route(around, "a", "nowhere") is None
    assert graph.clusters(around) == [["a", "b", "c", "d", "e"], ["x", "y"]]


# In the archive

def test_what_lies_between_can_be_worked_out_again(archive, worlds):
    proof = worlds.verify()
    assert proof == {"universes": 10, "mysteries": proof["mysteries"], "same_connections": True, "same_mysteries": True, "flaws": []}
    assert proof["mysteries"] >= 2
    assert anomaly(archive, seed=999).verify() == proof  # the seed was chosen once


def test_the_dream_economy_stays_sealed(archive, worlds):
    before = rows(archive, f"SELECT md5(u::text) h FROM universes u WHERE id = '{DREAMS}'")
    assert not worlds.between.is_open(DREAMS) and DREAMS not in json.dumps([m["structure"] for m in worlds.between.mysteries()])
    dreams = archive.universe(DREAMS)
    assert worlds.lay_over(dreams, "dreambank.uni", "<p>x</p>") == "<p>x</p>" and worlds.listen(dreams) is None and worlds.strays(DREAMS, "key") == []
    assert before == rows(archive, f"SELECT md5(u::text) h FROM universes u WHERE id = '{DREAMS}'")


def test_universes_know_nothing_of_it(archive):
    universes = settle(archive, 10)
    tables = "universes sites pages facts findings happenings inhabitants editions links drafts events".split()
    def state():
        return {t: rows(archive, f"SELECT md5(coalesce(string_agg(x::text, '' ORDER BY x::text), '')) h FROM {t} x")[0]["h"] for t in tables}  # noqa: E306
    before, one = state(), anomaly(archive)
    for universe in universes:
        one.join(universe)
    play(one, archive)
    assert state() == before


def test_joining_twice_changes_nothing(archive, worlds):
    before = (worlds.between.connections(), worlds.between.mysteries())
    worlds.join(archive.universe(FOUND[0]["universe"]))
    assert (worlds.between.connections(), worlds.between.mysteries()) == before


@pytest.mark.parametrize("statement", [
    "UPDATE mysteries SET structure = '{}'", "DELETE FROM mysteries", "UPDATE clues SET needs = '{}', after = 0", "UPDATE clues SET universe_id = universe_id, host = NULL, channel = 'signal'",
    "UPDATE nodes SET seed = 1", "DELETE FROM connections", "UPDATE connections SET kind = 'origin'",
    "INSERT INTO connections (a, b, kind) SELECT b, a, 'touch' FROM connections LIMIT 1", "INSERT INTO connections (a, b, kind) VALUES ('U-00001', 'U-99999', 'touch')",
    f"INSERT INTO clues SELECT mystery, n + 90, '{DREAMS}', channel, NULL, NULL, needs, after FROM clues LIMIT 1",
])
def test_what_is_settled_stays_settled(archive, worlds, statement):
    with pytest.raises(psycopg.errors.Error):
        rows(archive, statement + " RETURNING 1")


# Playing

def play(one, archive, stop_after: int = 99) -> dict:
    """Goes through the first mystery with nothing but what has been found, as a visitor would."""
    number, read = 1, ""
    first = one.between.mystery(number)["worlds"][0]
    heard = one.listen(archive.universe(first))
    read, steps = heard["text"], 1
    for _ in range(40):
        thread = next(t for t in one.journal()["threads"] if t["number"] == number)
        if thread["opened"] or steps >= stop_after:
            return thread
        progress = False
        for place in dict.fromkeys(re.findall(r"Listen to (U-\d{5})\.", read)):
            if heard := one.listen(archive.universe(place)):
                read, progress, steps = f"{read} {heard['text']}", True, steps + 1
        for host, place in dict.fromkeys(re.findall(r"Look at (\S+), (U-\d{5})\.", read)):
            for n, text in re.findall(rf'href="anomaly:{number}\.(\d+)"[^>]*>([^<]*)<', one.lay_over(archive.universe(place), host, "<main><p>a</p></main>")):
                if one.keep(archive.universe(place), number, int(n)):
                    read, progress, steps = f"{read} {text.replace('&#x27;', chr(39))}", True, steps + 1
        for host, place, word in dict.fromkeys(re.findall(r"Write to whoever answers at (\S+), (U-\d{5}), and mention the (\w+)\.", read)):
            if aside := one.beside(archive.universe(place), {"keeper": True, "host": host}, f"Do you know anything about a {word}?"):
                read, progress, steps = f"{read} {aside['text']}", True, steps + 1
        for word, place in dict.fromkeys(re.findall(r"Search for the (\w+) in (U-\d{5})\.", read)):
            for stray in one.strays(place, f"old {word}"):
                if one.keep(archive.universe(place), number, stray["n"]):
                    read, progress, steps = f"{read} {stray['text']}", True, steps + 1
        if progress:
            continue
        stage = next(s for s in reversed(thread["stages"]) if s["answer"] is None)
        if stage["kind"] == "figures":
            return thread
        ink = [option for option in stage["options"] if one.conclude(number, option) == "holds"]
        assert len(ink) == 1, "every clue is found, so one answer holds"
        thread = next(t for t in one.journal()["threads"] if t["number"] == number)
        read += " " + " ".join(lead for s in thread["stages"] for lead in s["leads"])
    raise AssertionError("got nowhere")


def solve_figures(thread) -> str:
    """From the words alone, by trying every number against every sentence."""
    said = " ".join(one["text"] for one in thread["found"])
    every = {puzzles.say(one, {}): one for one in [
        *(["sum", n] for n in range(46)), ["different"], *(["pair", i, j, n] for i in range(5) for j in range(i + 1, 5) for n in range(19)),
        *(["more", i, j, n] for i in range(5) for j in range(5) for n in range(1, 10)), *([k, i, j] for k in ("larger", "equal", "double") for i in range(5) for j in range(5)),
        *(["odd", i, n] for i in range(5) for n in (0, 1)), *([k, n] for k in ("contains", "without") for n in range(10))]}
    known = [constraint for sentence, constraint in every.items() if sentence in said]
    possible = puzzles.left(None, known)
    assert len(possible) == 1, (known, possible[:5])
    return "U-" + "".join(map(str, possible[0]))


def test_a_mystery_from_the_first_signal_to_the_last_figure(archive, worlds):
    thread = play(worlds, archive)
    hidden = worlds.between.mystery(1)["hidden"]
    assert [stage["answer"] is not None for stage in thread["stages"]] == [True, True, False]
    assert solve_figures(thread) == hidden and hidden not in str(worlds.journal()) and hidden not in str(worlds.atlas())
    assert worlds.tune(hidden) == (True, worlds.between.mystery(1)["wish"])
    assert worlds.tune(hidden)[0], "it can be tuned to again if the signal was lost"
    # The place is found with what the mystery says of it, and carries its sigil.
    genesis = seeker(archive)
    genesis.found, genesis.hidden = worlds.join, worlds.is_hidden
    place = archive.universe(genesis.find(genesis.seek(worlds.between.mystery(1)["wish"], hidden)))
    assert place["seed"] == seed_of(hidden, worlds.between.mystery(1)["wish"]) and place["genesis"]["identity"]["sigil"] == worlds.sigil(1) == identity(place["seed"])["sigil"]
    assert next(t for t in worlds.journal()["threads"] if t["number"] == 1)["opened"] == hidden
    assert any(row["kind"] == "origin" and hidden in (row["a"], row["b"]) for row in worlds.atlas()["connections"])
    assert worlds.verify()["same_mysteries"] and worlds.verify()["same_connections"]


def test_nothing_is_told_before_it_is_found(archive, worlds):
    assert worlds.journal() == {"threads": [], "notes": ""} and worlds.atlas()["connections"] == [] and worlds.atlas()["signals"]
    made = worlds.between.mystery(1)["structure"]
    first = archive.universe(made["worlds"][0])
    later = next(clue for clue in made["clues"] if clue["needs"])
    assert not worlds.keep(archive.universe(later["universe"]), 1, later["n"]) and worlds.journal()["threads"] == []
    assert worlds.conclude(1, made["stages"][0]["answer"]) == "early"
    heard = worlds.listen(first)
    assert heard["kept"] and "same person" in heard["text"]
    assert worlds.conclude(1, made["stages"][0]["answer"]) == "early"  # right, but nobody could know
    thread = str(worlds.journal())
    assert made["hidden"] not in thread and "Five figures" not in thread and made["stages"][1]["answer"] not in thread
    assert [row["kind"] for row in worlds.atlas()["connections"]].count("touch") >= 1 and not any(row["kind"] == "double" for row in worlds.atlas()["connections"])


def test_wrong_conclusions_fade_and_right_ones_hold(archive, worlds):
    thread = play(worlds, archive, stop_after=1)
    made = worlds.between.mystery(1)["structure"]
    for clue in [c for c in made["clues"] if c["stage"] == 0]:
        worlds.keep(archive.universe(clue["universe"]), 1, clue["n"])
    wrong = next(option for option in made["stages"][0]["options"] if option != made["stages"][0]["answer"])
    assert [worlds.conclude(1, wrong), worlds.conclude(1, wrong), worlds.conclude(1, made["stages"][0]["answer"])] == ["fades", "fades", "holds"]
    double = next(row for row in worlds.atlas()["connections"] if row["kind"] == "double")
    assert made["stages"][0]["answer"] in double["said"] and thread["artifact"] == made["artifact"]
    # From now on, and not before, each of them has heard the other's name. Nothing else.
    first, second = made["stages"][0]["at"]
    assert worlds.also(first, made["stages"][0]["known"]) == made["stages"][0]["answer"] and worlds.also(second, made["stages"][0]["answer"]) == made["stages"][0]["known"]
    assert worlds.also(second, wrong) is None


def test_hidden_places_do_not_answer_by_chance(archive, worlds, database_url):
    hidden = worlds.between.mystery(1)["hidden"]
    assert worlds.tune("U-31313") is None and worlds.tune(hidden) == (False, f"Something is at {hidden}. It does not answer.")
    play(worlds, archive, stop_after=1)
    assert "guessing" in worlds.tune(hidden)[1]
    genesis = seeker(archive)
    genesis.hidden = lambda place: True
    with pytest.raises(Exception):
        genesis.seek("")  # nowhere is left that is not hidden


def test_those_who_cannot_answer_any_more_are_not_needed(archive, worlds):
    """A clue that somebody was to pass on is on their site if they are dead."""
    row = next(row for m in worlds.between.mysteries() for row in worlds.between.rows("SELECT * FROM clues WHERE mystery = %s AND channel = 'letter'", m["number"]))
    for stage in range(row["after"]):
        worlds.between.conclude(row["mystery"], stage)
    for _ in range(9):
        for other in worlds.between.within_reach():
            if other["mystery"] == row["mystery"] and other["n"] != row["n"]:
                worlds.between.keep(other["mystery"], other["n"], None)
    universe = archive.universe(row["universe_id"])
    site = rows(archive, f"SELECT id FROM sites WHERE universe_id = '{universe['id']}' AND host = '{row['host']}'")[0]["id"]
    archive.add_inhabitant(universe["id"], site, {"keeper": True, "name": "Ada Moss", "occupation": "Clerk", "medium": "letter", "persona": {}}, [])
    link = f'anomaly:{row["mystery"]}.{row["n"]}"'
    assert link not in worlds.lay_over(universe, row["host"], "<p>x</p>")
    gone = {**universe, "now": {"conditions": [{"who": "Ada Moss", "since": 1, "cannot": "x", "unless": "y", "law": "Dead."}]}}
    assert link in worlds.lay_over(gone, row["host"], "<p>x</p>")


# On pages

def test_a_trace_is_laid_over_and_always_in_the_same_place():
    html = "<header><p>H</p></header><main><p>One.</p><table><tr><td><p>cell</p></td></tr></table><p>Two.</p></main><footer><p>F</p></footer>"
    assert insert(html, "#", 5) == insert(html, "#", 5)
    for where in range(9):
        laid = insert(html, "#", where)
        assert laid.replace("#", "") == html and "<td><p>cell</p>#" not in laid and not laid.startswith("<header><p>H</p>#")
    assert insert("plain", "#", 3) == "plain#"


def test_parallels():
    def event(what, kind=None, day=0, year=1):
        return {"what": what, "kind": kind, "day": day, "year": year, "when": what}
    here = [event("Coffee was banned."), event("A roof fell.", "collapse", 100), event("Rent rose.", "dearer", 5)]
    there = [event("The caffeine laws were passed."), event("Part of the archive collapsed.", "collapse", 104)]
    assert [one["what"] for one in parallel(here, there, Topics())] == ["A roof fell.", "Part of the archive collapsed."]
    assert [one["what"] for one in parallel(here[:1], there, Topics())] == ["Coffee was banned.", "The caffeine laws were passed."]
    assert parallel(here[2:], there, Topics()) is None


# Telling

@pytest.mark.parametrize("told, fine", [
    ({}, True), ({"account": "There are 3 of them on it. It hums."}, False), ({"whisper": "Look for the second one."}, False), ({"title": "The clue"}, False),
    ({"account": "It belonged to PERSON once. It hums."}, False), ({"account": "It belonged to somebody"}, False), ({"title": "a b c d e f g h i"}, False),
])
def test_a_telling_gives_nothing_away(told, fine):
    made, _ = made_of(1)[0]
    base = {"title": "On the shelf", "account": "It is dull and small. The room is quieter with it.", "whisper": "I should not have kept it."}
    person = made["stages"][0]["options"][0]
    told = {**base, **{key: value.replace("PERSON", person) for key, value in told.items()}}
    assert (objection(Dressing(**told), made) == "") is fine


def test_a_mystery_does_not_need_the_model(archive, worlds):
    class Useless(FakeModel):
        def ask(self, *_):
            return Dressing(title="Clue 1", account="Two.", whisper="Three"), "useless"

    worlds.model = Useless()
    play(worlds, archive, stop_after=1)
    before = worlds.between.mystery(1)["structure"]
    assert worlds.journal()["threads"][0]["title"] and worlds.dress(1) is False and not worlds.may_dress(1)
    assert worlds.between.mystery(1)["structure"] == before and worlds.journal()["threads"][0]["title"]


# Over HTTP

def test_over_http(archive, database_url):
    universes = settle(archive, 4)
    settings = Settings(_env_file=None, database_url=database_url, prefetch_pages=0, multiverse_seed=SEED, chronos_pace=0)
    with TestClient(create_app(settings, FakeModel())) as client:
        assert client.get("/multiverse").json() == {"open": [], "connections": [], "signals": [], "clusters": []}
        for universe in universes:
            client.post(f"/universes/{universe['id']}/unseal")
        atlas = client.get("/multiverse").json()
        assert len(atlas["open"]) == 4 and atlas["signals"] and atlas["connections"] == []
        between = client.app.state.anomaly.between
        made = between.mystery(1)["structure"]
        heard = client.post(f"/universes/{atlas['signals'][0]}/listen").json()["heard"]
        again = client.post(f"/universes/{atlas['signals'][0]}/listen").json()["heard"]
        assert heard["kept"] and (again is None or again["mystery"] != heard["mystery"])  # each thing is heard once
        done = set()
        for _ in range(30):
            for row in between.within_reach():
                clue, at = row["clue"], f"/universes/{row['universe_id']}"
                if clue["channel"] == "page":
                    if not archive.page(row["universe_id"], clue["host"]):  # not from afar
                        assert client.post("/journal/keep", json={"mystery": row["mystery"], "n": row["n"]}).json() == {"kept": False}
                    html = client.post(f"{at}/visit", json={"address": clue["host"]}).json()["html"]
                    assert f"anomaly:{row['mystery']}.{row['n']}" in html and f"anomaly:{row['mystery']}" not in archive.page(row["universe_id"], clue["host"])["html"]
                    assert client.post("/journal/keep", json={"mystery": row["mystery"], "n": row["n"]}).json() == {"kept": True}
                elif clue["channel"] == "letter":
                    client.post(f"{at}/visit", json={"address": clue["host"]})
                    person = client.post(f"{at}/inhabitants", json={"address": clue["host"]}).json()
                    for text, comes in (("Good morning.", False), (f"I am looking for a {clue['keyword']}.", True)):
                        said = [json.loads(line) for line in client.post(f"{at}/inhabitants/{person['id']}/messages", json={"text": text}).text.splitlines()]
                        assert bool(said[-1]["done"]["aside"]) is comes
                    kept = client.get(f"{at}/inhabitants/{person['id']}").json()["messages"]
                    assert kept[-1]["aside"]["text"] and kept[-1]["aside"]["text"] not in kept[-1]["text"]
                elif clue["channel"] == "search":
                    assert client.post(f"{at}/search", json={"query": "nothing in particular"}).json()["strays"] == []
                    stray = client.post(f"{at}/search", json={"query": f"old {clue['keyword']}"}).json()["strays"][0]
                    assert client.post("/journal/keep", json={"mystery": stray["mystery"], "n": stray["n"]}).json() == {"kept": True}
                else:
                    client.post(f"{at}/listen")
                done.add((row["mystery"], row["n"]))
            drawn = between.drawn(1)
            if drawn < 2:
                client.post("/journal/conclude", json={"mystery": 1, "answer": made["stages"][drawn]["answer"]})
        assert {n for m, n in done if m == 1} == set(range(len(made["clues"]))) - {0} and between.drawn(1) == 2
        assert client.post("/journal/1/tell").json() == {"told": True} and "Placeholder on the shelf" in [t["title"] for t in client.get("/journal").json()["threads"]]
        assert client.post("/journal/notes", json={"text": "It was the key."}).json() == {"notes": "It was the key."}
        a, b = made["worlds"][:2]
        assert client.get("/multiverse/route", params={"a": a, "b": b}).json() == {"way": [a, b]}
        assert client.post("/signals", json={"universe_id": made["hidden"]}).status_code == 202
        for _ in range(100):
            if any(u["id"] == made["hidden"] for u in client.get("/universes").json()):
                break
            time.sleep(0.1)
    with TestClient(create_app(settings, FakeModel())) as client:  # and tomorrow
        journal = client.get("/journal").json()
        assert journal["notes"] == "It was the key." and next(t for t in journal["threads"] if t["number"] == 1)["opened"] == made["hidden"]
        assert client.app.state.anomaly.verify()["flaws"] == []


def test_a_visitor_who_only_reads_finds_the_hidden_place(archive, database_url):
    """Without ever looking into the database: from the first signal to a universe that answers."""
    universes = settle(archive, 6)
    settings = Settings(_env_file=None, database_url=database_url, prefetch_pages=0, multiverse_seed=SEED, chronos_pace=0)
    with TestClient(create_app(settings, FakeModel())) as client:
        for universe in universes:
            client.post(f"/universes/{universe['id']}/unseal")

        def ask(path, body=None):
            answer = client.get(path) if body is None else client.post(path, json=body)
            assert answer.status_code == 200, (path, answer.text)
            return answer.json()

        def write(place, person, text):
            return json.loads(client.post(f"/universes/{place}/inhabitants/{person}/messages", json={"text": text}).text.splitlines()[-1])["done"]

        for begin in ask("/multiverse")["signals"]:
            number, hidden = visitor.solve(ask, write, begin)
            assert hidden not in json.dumps([ask("/journal"), ask("/multiverse")])
            assert client.post("/signals", json={"universe_id": f"U-{(int(hidden[2:]) + 1) % 99999 + 1:05}"}).status_code in (202, 404)
            assert client.post("/signals", json={"universe_id": hidden}).status_code == 202


def test_the_model_is_never_given_an_aside(archive):
    from engines.echo.engine import Echo
    from tests.test_chronos import met
    from tests.test_echo import Talker

    dreams, model = archive.universe(DREAMS), Talker("One.", "Two.")
    one = Echo(archive, model, Topics(), beside=lambda *_: {"text": "THE THING", "mystery": 1, "n": 1}, also=lambda *_: "Ada Moss")
    _, page = met(archive, dreams)
    person = one.meet(dreams, page, None)
    for _ in range(2):
        archive.add_message(DREAMS, person["id"], True, "Hello.", "")
        assert one.answer(dreams, person["id"], lambda _: None)["aside"]["text"] == "THE THING"
    assert not any("THE THING" in prompt for prompt in model.prompts) and "call you Ada Moss" in model.prompts[0]
