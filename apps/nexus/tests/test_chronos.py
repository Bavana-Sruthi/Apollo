"""Time: that it is the same every time, that nothing in it contradicts anything, and that nothing in it is lost."""
import copy
import json
import threading
import time as real
import tracemalloc
from datetime import datetime, timedelta, timezone

import psycopg
import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from engines.canon.rules import checks
from engines.chronos import simulate
from engines.chronos.engine import AT_MOST, BETWEEN, Chronos
from engines.chronos.kinds import CHANCES, KINDS, REST
from engines.chronos.world import LEVELS, YEAR, Dice, ago, date_of, setting, the, touches
from engines.echo.engine import Echo, Nobody
from engines.echo.knowledge import tidings
from engines.oracle.engine import Oracle
from engines.weaver.engine import Weaver
from models.developments import Development
from models.worlds import Breaches, Inspection
from services.fake_model import FakeModel
from services.settings import Settings
from tests.test_echo import Talker
from tests.test_genesis import discover
from tests.test_oracle import Forbidden, Topics, addresses
from tests.test_words import Writer, rows, words

DREAMS = "U-00001"
START = datetime(2026, 1, 1, tzinfo=timezone.utc)


class Watch:
    """A clock on the wall that moves only when told to."""

    def __init__(self):
        self.now = START

    def __call__(self):
        return self.now

    def wait(self, **by):
        self.now += timedelta(**by)


@pytest.fixture
def watch():
    return Watch()


@pytest.fixture
def scratch(archive):
    """A copy of the Dream Economy under another name. The original is never given a clock here."""
    world = archive.universe(DREAMS)
    facts = [(f["subject"], f["attribute"], f["value"], f["statement"]) for f in archive.first_facts(DREAMS)]
    world["genesis"]["checks"] = checks(world)  # which are found by the ID otherwise
    archive.add_universe({**world, "id": "U-90001", "seed": 90001, "name": "The Dream Economy Again"},
                         [{**site, "style_notes": ""} for site in archive.sites(DREAMS)], facts, "test")
    return archive.universe("U-90001")


def chronos(archive, watch, model=None, pace=1):
    return Chronos(archive, model or Forbidden(), pace, watch)


@pytest.fixture
def running(archive, scratch, watch):
    """A universe two years on."""
    one = chronos(archive, watch)
    one.begin(scratch)
    watch.wait(days=2 * YEAR)
    one.now(scratch)
    return one


def place_of(archive, universe):
    return setting(universe, archive.first_facts(universe["id"]))


def lived(place, days, inputs=()):
    state = simulate.start(place)
    return list(simulate.run(place, state, days, inputs)), state


# The same every time

def test_the_same_seed_gives_the_same_history(archive, scratch):
    place = place_of(archive, scratch)
    events, state = lived(place, 3650)
    assert (events, state) == lived(place, 3650)
    assert events[-1]["hash"] != lived(setting({**scratch, "seed": 90002}, archive.first_facts(DREAMS)), 3650)[0][-1]["hash"]


@pytest.mark.parametrize("step", [1, 7, 91, 1000])
def test_it_does_not_matter_how_often_anybody_looks(archive, scratch, step):
    place = place_of(archive, scratch)
    events, state = simulate.start(place), None
    state, events = events, []
    for day in range(0, 1460 + step, step):
        # As it is after being saved and read again.
        state = json.loads(json.dumps(state))
        events += simulate.run(place, state, min(day, 1460))
    assert (events, state) == lived(place, 1460)


def test_history_is_the_same_on_every_computer(archive, scratch):
    """If this fails, the simulation has changed: universes would no longer be reproduced from their seeds."""
    assert Dice(7).roll(1000, "a", 1) == 542 and [Dice(1).between(1, 6, n) for n in range(6)] == [3, 4, 2, 5, 3, 3]
    assert lived(place_of(archive, scratch), 3650)[0][-1]["hash"] == GOLDEN


GOLDEN = "6af706c45af56ee914e451996f6d97b0"


def test_the_state_can_be_told_from_the_events(archive, scratch):
    place = place_of(archive, scratch)
    events, state = lived(place, 3650)
    told = simulate.replay(place, json.loads(json.dumps(events)))
    assert all(told[key] == state[key] for key in told if key not in ("queue", "day"))


@pytest.mark.parametrize("change", [{"statement": "It was otherwise."}, {"day": 1}, {"cause": None}, {"effects": []}])
def test_a_changed_past_is_noticed(archive, scratch, change):
    place = place_of(archive, scratch)
    events = lived(place, 1000)[0]
    at = next(n for n, event in enumerate(events) if event["cause"] and event["day"] > 1)
    events[at] = {**events[at], **change}
    with pytest.raises(ValueError, match=f"event {at + 1} "):
        simulate.replay(place, events)
    with pytest.raises(ValueError):
        simulate.replay(place, lived(place, 1000)[0][1:])


# Nothing impossible

@pytest.mark.parametrize("seed", range(1, 13))
def test_twenty_years_hold_together(archive, scratch, seed):
    universe = {**scratch, "seed": seed * 7919}
    place = setting(universe, archive.first_facts(DREAMS))
    state, seen, gone, last = simulate.start(place), {}, set(place.silent), {}
    for event in simulate.run(place, state, 20 * YEAR):
        seen[event["seq"]] = event
        assert event["day"] >= max((one["day"] for one in list(seen.values())[-2:]), default=0)
        if event["cause"]:
            assert seen[event["cause"]]["day"] <= event["day"] and seen[event["cause"]]["weight"] > 0
        if event["kind"] not in {kind.__name__ for kinds in CHANCES.values() for kind in kinds} | {"quarter"}:
            assert event["cause"], f"{event['kind']} came out of nothing"
        for name in gone:  # the dead are remembered, and do nothing
            assert name not in event["statement"] or event["kind"] == "remembrance"
        for name in event["about"]:
            assert event["day"] - last.get((event["kind"], name), -9999) >= REST.get(event["kind"], 30)
            last[event["kind"], name] = event["day"]
        gone |= {effect[1] for effect in event["effects"] if effect[0] == "dead"}
        assert all(0 <= level <= 1000 for level in [*state["levels"].values(), *state["standing"].values()])
        holders = [holder for holder in state["posts"].values() if holder]
        assert len(holders) == len(set(holders)) and not gone & set(holders)
        assert all(value >= 1 and value <= place.prices[thing]["value"] * 6 for thing, value in state["prices"].items())
    assert 300 < len(seen) < 1200 and 700 < state["population"] < 1500 and len(state["dead"]) < 20
    for level in LEVELS:
        assert 100 < state["levels"][level] < 950
    assert {event["domain"] for event in seen.values()} == {*CHANCES, "ledger"}


def test_every_kind_happens_somewhere(archive, scratch):
    facts, kinds = archive.first_facts(DREAMS), set()
    for seed in range(12):
        kinds |= {event["kind"] for event in lived(setting({**scratch, "seed": seed}, facts), 15 * YEAR)[0]}
    assert kinds == {*KINDS, "quarter"}


def test_nothing_is_made_up_about_what_the_laws_mention():
    assert touches("a kind of bell", "Bells are illegal here.") and not touches("a kind of kettle", "Bells are illegal here.")


@pytest.mark.parametrize("effect", [["dead", "Odalys Venn"], ["post", "Governor of the Central Dream Reserve", "Basil Threnody"], ["post", "Nobody's post", None],
                                    ["price", "loaf of bread", 0], ["price", "loaf of bread", 3], ["price", "moonlight", 3], ["repeal", "No hats"],
                                    ["standing", "Nowhere", 5], ["level", "prosperity", 900], ["level", "luck", 5]])
def test_unsound_events_are_refused(archive, scratch, effect):
    place = place_of(archive, scratch)
    event = {"seq": 1, "day": 0, "cause": None, "effects": [effect]}
    assert not simulate.sound(place, simulate.start(place), event)
    assert simulate.sound(place, simulate.start(place), {**event, "effects": [["level", "order", 5]]})
    assert not simulate.sound(place, simulate.start(place), {**event, "effects": [], "cause": 1})


def test_small_words():
    assert (the("Central Dream Reserve"), the("The Pillow"), the("Orla's Bank"), the("Somnambulists' Union"), the("Marlmoor Line")) == (
        "the Central Dream Reserve", "The Pillow", "Orla's Bank", "the Somnambulists' Union", "Marlmoor Line")
    assert date_of(2186, 0) == (2186, 1) and date_of(2186, 365) == (2187, 1) and date_of(2186, 729) == (2187, 365)
    assert [ago(n) for n in (0, 1, 9, 90, 900)] == ["today", "yesterday", "9 days ago", "3 months ago", "2 years ago"]


# Clocks

def test_time_passes_only_where_there_is_a_clock(archive, scratch, watch):
    one = chronos(archive, watch)
    before = rows(archive, "SELECT (SELECT md5(string_agg(f::text, '' ORDER BY id)) FROM facts f) f, (SELECT md5(string_agg(u::text, '' ORDER BY id)) FROM universes u) u")
    watch.wait(days=900)
    assert one.now(archive.universe(DREAMS)) == archive.universe(DREAMS)
    assert one.time(archive.universe(DREAMS))["running"] is False
    assert archive.clock(DREAMS) is None and rows(archive, "SELECT count(*) n FROM happenings")[0]["n"] == 0
    assert before == rows(archive, "SELECT (SELECT md5(string_agg(f::text, '' ORDER BY id)) FROM facts f) f, (SELECT md5(string_agg(u::text, '' ORDER BY id)) FROM universes u) u")


def test_nothing_runs_until_somebody_comes_back(archive, scratch, watch):
    one = chronos(archive, watch, pace=2)
    one.begin(scratch)
    watch.wait(days=200)
    assert archive.clock(scratch["id"])["day"] == 0
    assert one.now(scratch)["now"]["day"] == 400 and one.now(scratch)["year"] == scratch["year"] + 1
    assert archive.universe(scratch["id"]) == scratch  # as it was found


def test_pausing_resuming_and_pace(archive, scratch, watch):
    one = chronos(archive, watch, pace=1)
    one.begin(scratch)

    def day():
        return one.now(scratch)["now"]["day"]

    watch.wait(days=10, hours=12)
    one.set(scratch, running=False)
    watch.wait(days=500)
    assert day() == 10
    one.set(scratch, running=True, pace=10)
    watch.wait(hours=11)  # half a day was left over from before, and nearly five are new
    assert day() == 15
    one.set(scratch, running=False, skip=100)
    assert day() == 115
    one.set(scratch, running=True)
    watch.wait(days=-3)  # somebody set the computer's clock back
    assert day() == 115
    assert [event["type"] for event in rows(archive, f"SELECT type FROM events WHERE universe_id = '{scratch['id']}' AND type LIKE 'time%' ORDER BY id")] == \
        ["time.began"] + ["time.set"] * 4


def test_time_that_is_told_to_run_runs(archive, scratch, watch):
    one = chronos(archive, watch, pace=0)
    one.begin(scratch)
    watch.wait(days=9)
    assert one.now(scratch)["now"]["day"] == 0 and one.time(scratch)["running"] is False
    one.set(scratch, running=True)
    watch.wait(days=2)
    assert one.now(scratch)["now"]["day"] == 48


def test_a_long_absence_has_an_end(archive, scratch, watch):
    one = chronos(archive, watch, pace=365)
    one.begin(scratch)
    watch.wait(days=100)
    assert one.now(scratch)["now"]["day"] == AT_MOST
    assert one.now(scratch)["now"]["day"] == AT_MOST  # and is not made up for later
    watch.wait(days=1)
    assert one.now(scratch)["now"]["day"] == AT_MOST + 365


def test_what_was_missed_is_told_once(archive, scratch, running, watch):
    away = running.time(scratch, arrive=True)["away"]
    assert away["days"] == 730 and 1 <= len(away["events"]) <= 4 and all(event["weight"] >= 2 for event in away["events"])
    assert running.time(scratch)["away"] is None


# Kept

def test_history_survives_and_can_be_worked_out_again(archive, scratch, running, watch, database_url):
    events = archive.happenings(scratch["id"], least=0, limit=None)
    assert len(events) > 40 and events == lived(place_of(archive, scratch), 730)[0]
    tomorrow = chronos(type(archive)(database_url), watch)
    tomorrow.archive.pool.open()
    watch.wait(days=400)
    assert tomorrow.now(scratch)["now"]["day"] == 1130
    assert tomorrow.verify(scratch) == {"events": len(archive.happenings(scratch["id"], least=0, limit=None)), "from_events": True, "from_seed": True}
    tomorrow.archive.close()


def test_two_visitors_at_once_live_through_it_once(archive, scratch, watch):
    one = chronos(archive, watch)
    one.begin(scratch)
    watch.wait(days=800)
    threads = [threading.Thread(target=one.now, args=(scratch,)) for _ in range(6)]
    [thread.start() for thread in threads]
    [thread.join() for thread in threads]
    assert one.verify(scratch)["from_seed"] and archive.clock(scratch["id"])["day"] == 800


def test_half_a_history_is_never_saved(archive, scratch, watch, monkeypatch):
    one = chronos(archive, watch)
    one.begin(scratch)
    watch.wait(days=800)
    from services.archive import Time
    save = Time.save
    monkeypatch.setattr(Time, "save", lambda *_: 1 / 0)
    with pytest.raises(ZeroDivisionError):
        one.now(scratch)
    assert archive.happenings(scratch["id"], least=0) == [] and archive.clock(scratch["id"])["day"] == 0
    assert rows(archive, "SELECT count(*) n FROM facts WHERE made_by IS NOT NULL")[0]["n"] == 0
    monkeypatch.setattr(Time, "save", save)
    one.now(scratch)
    assert one.verify(scratch)["from_seed"]


@pytest.mark.parametrize("statement", [
    "UPDATE happenings SET statement = 'It was otherwise.' WHERE seq = 3", "DELETE FROM happenings WHERE seq = 3",
    "UPDATE facts SET value = 'x' WHERE made_by IS NOT NULL", "UPDATE facts SET statement = 'x' WHERE made_by IS NULL", "DELETE FROM facts",
    "UPDATE facts SET until = NULL, ended_by = NULL WHERE until IS NOT NULL", "UPDATE facts SET until = 5 WHERE until IS NULL",
    "UPDATE facts SET until = until + 1 WHERE until IS NOT NULL",
    "INSERT INTO happenings SELECT universe_id, seq + 5, day, domain, kind, weight, headline, statement, about, cause, origin, effects, hash FROM happenings ORDER BY seq DESC LIMIT 1",
    "INSERT INTO happenings SELECT universe_id, seq + 1, 0, domain, kind, weight, headline, statement, about, cause, origin, effects, hash FROM happenings ORDER BY seq DESC LIMIT 1",
    "INSERT INTO happenings SELECT universe_id, seq + 1, day, domain, kind, weight, headline, statement, about, seq + 1, origin, effects, hash FROM happenings ORDER BY seq DESC LIMIT 1",
])
def test_the_database_keeps_the_past(archive, running, statement):
    with pytest.raises(psycopg.errors.Error):
        rows(archive, statement + " RETURNING 1")


# Facts

def test_facts_hold_for_a_time(archive, scratch, running):
    changes = [event for event in archive.happenings(scratch["id"], limit=None) if any(e[:2] == ["price", "loaf of bread"] for e in event["effects"])]
    values = [next(f["value"] for f in archive.facts_on(scratch["id"], day) if f["subject"] == "loaf of bread")
              for day in (0, *(event["day"] for event in changes))]
    assert values == ["đ3", *(f"đ{next(e[2] for e in event['effects'] if e[0] == 'price')}" for event in changes)] and len(changes) >= 2
    history = rows(archive, f"SELECT value, since, until, made_by, ended_by FROM facts WHERE universe_id = '{scratch['id']}' AND subject = 'loaf of bread' ORDER BY id")
    assert history[0]["since"] is None and history[-1]["until"] is None
    for old, new in zip(history, history[1:]):
        assert (old["until"], old["ended_by"]) == (new["since"], new["made_by"])
    now = [f for f in archive.founding_facts(scratch["id"]) if f["subject"] == "loaf of bread"]
    assert [f["value"] for f in now] == [values[-1]] and values[-1] in now[0]["statement"]
    assert len({(f["subject"].lower(), f["attribute"].lower()) for f in archive.facts_on(scratch["id"], 300)}) == len(archive.facts_on(scratch["id"], 300))


def test_what_pages_said_about_it_ends_too(archive, scratch, watch):
    one = chronos(archive, watch)
    one.begin(scratch)
    details = [{"subject": "Morning bread", "attribute": "price", "value": "đ3"}, {"subject": "Bell rope", "attribute": "price", "value": "đ3"}]
    page, _ = Weaver(archive, Writer(words(details=details)), "content").visit(one.now(scratch), "dreambank.uni")
    assert len(archive.facts_from(page["id"])) == 2
    watch.wait(days=2 * YEAR)
    one.now(scratch)
    assert [fact["subject"] for fact in archive.facts_from(page["id"])] == ["Bell rope"]
    assert [f["subject"] for f in archive.facts_on(scratch["id"], 0) if f["value"] == "đ3" and "read" in f["subject"]] == ["loaf of bread", "Morning bread"]


def test_facts_and_state_agree(archive, scratch, running, watch):
    watch.wait(days=6 * YEAR)
    now = running.now(scratch)
    state, facts = archive.clock(scratch["id"])["state"], archive.facts_on(scratch["id"], now["now"]["day"])
    statements = {fact["statement"] for fact in facts}
    for title, holder in state["posts"].items():
        assert (f"{holder} is {title}." in statements) or not holder or title == "Governor of the Central Dream Reserve"
    assert {f["subject"] for f in facts if f["attribute"] == "died"} >= set(state["dead"])
    assert len([f for f in facts if f["attribute"].startswith("rule: ")]) == len(state["rules"])


def test_the_present_is_what_the_other_engines_see(archive, scratch, running, watch):
    watch.wait(days=3 * YEAR)
    now = running.now(scratch)
    state = archive.clock(scratch["id"])["state"]
    assert now["year"] == scratch["year"] + 5
    assert f"A loaf of bread costs about đ{state['prices']['loaf of bread']}." in checks(now)["always"]
    assert len(checks(now)["conditions"]) == 2 + len(state["dead"]) and checks(scratch) != checks(now)
    roles = {person["name"]: person["role"] for person in now["genesis"]["people"]}
    assert all(title in roles.get(holder, roles.get(f"Governor {holder}", title)) for title, holder in state["posts"].items() if holder)


# WEAVER

def test_new_editions_know_what_happened(archive, scratch, watch):
    one, model = chronos(archive, watch), Writer(words("Bread is dear. The Ministry of Sleep is hiring."), words())
    one.begin(scratch)
    weaver = Weaver(archive, model, "content")
    page, _ = weaver.visit(one.now(scratch), "dreamwatch.uni")
    assert page["day"] == 0 and one.since(one.now(scratch), page) == {"age": 0, "since": []}
    watch.wait(days=300)
    now = one.now(scratch)
    news = one.since(now, page)
    assert news["age"] == 300 and 1 <= len(news["since"]) <= 4 and all("Ministry of Sleep" in line or "Hesper" in line or "loaf" in line for line in news["since"])
    after = weaver.rewrite(now, "dreamwatch.uni", 1)
    assert "Since the last edition this has happened" in model.prompts[-1] and any(line in model.prompts[-1] for line in news["since"])
    assert after["day"] == 300 and one.since(now, after)["age"] == 0
    assert [(e["edition"], e["day"]) for e in archive.editions(page["id"])] == [(2, 300), (1, 0)]  # the old one is as it was
    weaver.visit(now, "dreambank.uni/notes")
    assert "talking about lately" in model.prompts[-1]


# ORACLE

def test_events_can_be_searched_for(archive, scratch, running):
    now, find = running.now(scratch), Oracle(archive, Forbidden(), Topics()).search
    event = next(e for e in archive.happenings(scratch["id"], least=2) if "Shortage" in e["headline"])
    result = find(now, event["headline"])["results"][0]
    year, day = date_of(scratch["year"], event["day"])
    assert result["title"] == event["headline"] and f"/{year}/{day}-" in result["address"] and not result["opened"]
    reports = rows(archive, "SELECT count(*) n, count(DISTINCT happening) d FROM findings WHERE happening IS NOT NULL")[0]
    assert reports["n"] == reports["d"] == len(archive.happenings(scratch["id"], least=2, limit=None))
    latest = [r["title"] for r in find(now, "latest news")["results"]]
    assert archive.happenings(scratch["id"], least=2, limit=None)[-1]["headline"] in latest[:3]
    assert "sleepedia.uni" in addresses(find(now, "encyclopedia"))  # sites are still there, for all the news on them
    model = Writer()
    Weaver(archive, model, "content").visit(now, result["address"])
    assert event["statement"] in model.prompts[0]  # what the report said is what gets written


# ECHO

def met(archive, universe, model=None):
    page, _ = Weaver(archive, Writer(words("Ask Basil Threnody or Prudence Akintola.")), "content").visit(universe, "dreambank.uni")
    return Echo(archive, model or Talker(), Topics()), page


def test_people_hear_of_things(archive, scratch, running):
    now = running.now(scratch)
    one, page = met(archive, now)
    person = one.meet(now, page, None)
    archive.add_message(now["id"], person["id"], True, "What is the news?", "")
    model = Talker()
    Echo(archive, model, Topics()).answer(now, person["id"], lambda _: None)
    told = model.prompts[0].split("What has happened there, as far as you know:\n")[1].split("\n\n")[0]
    assert "ago: " in told and 1 <= len(told.splitlines()) <= 4
    known = {row["how"] for row in rows(archive, "SELECT DISTINCT how FROM witnessed")}
    assert known == {"sure", "heard", "unknown"}
    kept = rows(archive, "SELECT seq, how FROM witnessed ORDER BY seq")
    archive.add_message(now["id"], person["id"], True, "And now?", "")
    one.answer(now, person["id"], lambda _: None)
    assert kept == rows(archive, "SELECT seq, how FROM witnessed ORDER BY seq")


def test_news_does_not_reach_everybody():
    person = {"name": "Ada Moss", "keeper": False, "occupation": "Baker", "site_name": "x", "site_description": ""}
    events = [{"seq": n, "hash": str(n), "weight": weight, "statement": "A thing."} for weight in (1, 2, 3) for n in range(200)]
    how = {weight: [tidings(person, e, Topics()) for e in events if e["weight"] == weight] for weight in (1, 2, 3)}
    assert set(how[3]) == {"sure"} and set(how[2]) == {"sure", "heard"} and how[1].count("unknown") > 100
    assert tidings(person, {**events[0], "statement": "Ada Moss fell out with a neighbour."}, Topics()) == "sure"


def test_work_changes_and_the_dead_do_not_answer(archive, scratch, watch):
    one = chronos(archive, watch)
    one.begin(scratch)
    now = one.now(scratch)
    echo, page = met(archive, now)
    prudence = next(p for p in echo.around(now, page)["people"] if p["name"] and "Akintola" in p["name"])
    person = echo.meet(now, page, prudence["name"])
    archive.add_message(now["id"], person["id"], True, "How are you?", "")
    later = copy.deepcopy(now)
    later["now"]["roles"][person["name"]] = "Formerly Governor"
    model = Talker()
    Echo(archive, model, Topics()).answer(later, person["id"], lambda _: None)
    assert "Formerly Governor" in model.systems[0]
    archive.add_message(now["id"], person["id"], True, "Are you there?", "")
    later["now"]["conditions"] = [{"who": "Prudence Akintola", "since": 2187, "cannot": "x", "unless": "y", "law": "Prudence Akintola died in 2187."}]
    with pytest.raises(Nobody, match="died in 2187"):
        echo.answer(later, person["id"], lambda _: None)


def test_people_notice_how_long_it_has_been(archive, scratch, watch):
    one = chronos(archive, watch)
    one.begin(scratch)
    model = Talker("Well.", "So.")
    echo, page = met(archive, one.now(scratch), model)
    person = echo.meet(one.now(scratch), page, None)
    for days in (0, 100):
        watch.wait(days=days)
        now = one.now(scratch)
        archive.add_message(now["id"], person["id"], True, "Hello again.", "")
        echo.answer(now, person["id"], lambda _: None)
    assert "You last heard from them" not in model.prompts[0] and "You last heard from them 3 months ago." in model.prompts[1]


# What the model imagines

class Dreamer(FakeModel):
    def __init__(self, *things, wrong="\0"):
        self.things, self.wrong, self.prompts = list(things), wrong, []

    def ask(self, purpose, system, prompt, shape):
        if shape is Development:
            assert purpose == "chronos"
            self.prompts.append(prompt)
            thing = {"domain": "culture", "headline": "Kettles", "statement": "Neighbours in the harbour quarter agreed to share nine kettles.", "because": -1, "effect": "good"}
            return Development.model_validate({**thing, **(self.things.pop(0) if self.things else {})}), "dreamer"
        if shape in (Inspection, Breaches):
            lines = [line for line in prompt.split("<statements>")[1].splitlines() if line[:1].isdigit()]
            return shape(checks=[{"n": n, "agrees": self.wrong not in line, "breaks": self.wrong in line} for n, line in enumerate(lines)]), "dreamer"
        return super().ask(purpose, system, prompt, shape)


def test_an_imagined_development_becomes_part_of_history(archive, scratch, running, watch):
    model = Dreamer({"because": 2})
    one = chronos(archive, watch, model)
    now = one.now(scratch)
    recent = archive.happenings(scratch["id"], limit=8, newest=True)[::-1]
    event = one.imagine(now)
    assert event["origin"] == "model" and event["day"] == 730 and event["cause"] == recent[2]["seq"]
    assert one.imagine(now) is None and not one.may_imagine(now)  # not again so soon
    watch.wait(days=BETWEEN)
    one.model = Forbidden()
    assert one.may_imagine(one.now(scratch))
    watch.wait(days=900)
    one.now(scratch)
    assert one.verify(scratch) == {"events": archive.clock(scratch["id"])["state"]["seq"], "from_events": True, "from_seed": True}  # without the model


@pytest.mark.parametrize("thing", [
    {"statement": "Synthetic dreams went on sale at every corner of the city."},  # a law
    {"statement": "Odalys Venn opened a small bakery by the harbour wall."},  # asleep
    {"statement": "Clerks found that the archive burned down in 2230 after a storm."},  # not yet
    {"statement": "Rowan Moss was appointed keeper of the city clocks after a vote."},  # the simulation's business
    {"statement": "A clerk sold nine umbrellas for đ40 in a single morning."}, {"statement": "It rained."},
    {"statement": "The Central Dream Reserve was founded by nine tired people in 2101."},  # known already
    {"statement": "Elbows were declared illegal in public by a show of hands."},  # what the inspection objects to
])
def test_what_cannot_have_happened_is_not_taken_in(archive, scratch, running, watch, thing):
    one = chronos(archive, watch, Dreamer(thing, thing, thing, wrong="Elbows"))
    before = archive.clock(scratch["id"])["state"]
    assert one.imagine(one.now(scratch)) is None
    assert archive.clock(scratch["id"])["state"] == before and len(one.model.prompts) == 3
    assert "could not be used" in one.model.prompts[1]


# Universes

def test_every_universe_has_its_own_time(archive, scratch, running, watch):
    other = discover(archive, place="U-20441")
    chronos(archive, watch, pace=3).begin(other)
    watch.wait(days=300)
    assert (running.now(scratch)["now"]["day"], running.now(other)["now"]["day"]) == (1030, 900)
    mine, theirs = ({e["statement"] for e in archive.happenings(u["id"], limit=None)} for u in (scratch, other))
    assert not mine & theirs and not any("Dream" in line or "Hesper" in line for line in theirs)
    seq = archive.happenings(scratch["id"], limit=1)[0]["seq"]
    with pytest.raises(psycopg.errors.ForeignKeyViolation):  # a fact of one universe cannot come from an event in another
        rows(archive, f"INSERT INTO facts (universe_id, subject, attribute, value, statement, made_by) VALUES ('{DREAMS}', 'a', 'b', 'c', 'd', {seq}) RETURNING 1")
    assert all(site["host"].endswith((".uni", ".club")) for site in archive.sites(scratch["id"]))
    found = Oracle(archive, Forbidden(), Topics()).search(running.now(other), "Port Hesper Ministry of Sleep")
    assert not any("Hesper" in result["title"] or ".uni" in result["address"] for result in found["results"])


def test_a_universe_found_from_now_on_has_a_clock(archive, watch):
    from tests.test_genesis import seeker

    genesis = seeker(archive)
    genesis.found = chronos(archive, watch).begin
    found = archive.universe(genesis.find(genesis.seek("", "U-20442")))
    assert archive.clock(found["id"])["running"] and archive.clock(DREAMS) is None


# Resources

def test_ten_years_are_light(archive, scratch, watch):
    place = place_of(archive, scratch)
    lived(place, 10)  # so that what is only worked out once is not counted
    tracemalloc.start()
    began = real.perf_counter()
    events, state = lived(place, 3650)
    spent, peak = real.perf_counter() - began, tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    assert spent < 5 and peak < 8_000_000 and len(json.dumps(state)) < 40_000


# Over HTTP

def test_over_http(archive, scratch, database_url):
    app = create_app(Settings(_env_file=None, database_url=database_url, prefetch_pages=0), FakeModel())
    with TestClient(app) as client:
        at = f"/universes/{scratch['id']}"
        assert client.get(f"{at}/time").json() == {"year": 2186, "day": 1, "running": False, "pace": 24.0, "passed": 0, "away": None}
        assert client.get(f"{at}/chronicle").json() == {"more": False, "events": [], "further": "never"}
        assert client.post(f"{at}/time", json={"skip": 9999}).status_code == 422 and client.post(f"{at}/time", json={"pace": 0}).status_code == 422
        client.post(f"{at}/visit", json={"address": "dreambank.uni"})
        after = client.post(f"{at}/time", json={"skip": 500, "running": False}).json()
        assert (after["year"], after["day"], after["passed"], after["running"]) == (2187, 136, 500, False) and after["away"]["days"] == 500
        assert client.post(f"{at}/time/arrive").json()["away"]["events"] and client.get(f"{at}/time").json()["away"] is None
        first = client.get(f"{at}/chronicle").json()
        assert first["events"][0]["seq"] > first["events"][-1]["seq"] and all(event["weight"] for event in first["events"])
        assert any(event["because"] for event in first["events"]) and any(event["led_to"] for event in first["events"])
        assert {event["domain"] for event in client.get(f"{at}/chronicle", params={"domain": "politics"}).json()["events"]} == {"politics"}
        assert client.get(f"{at}/chronicle", params={"domain": "ledger"}).status_code == 422
        assert first["further"] == "now" and client.post(f"{at}/chronicle/further").json() == {"found": True}
        assert client.get(f"{at}/chronicle").json()["further"] == "never"
        assert client.get(at).json()["year"] == 2187
        assert client.post(f"{at}/visit", json={"address": "dreambank.uni"}).json()["age"] == 500
        assert client.get(f"/universes/{DREAMS}").json()["year"] == 2186 and archive.clock(DREAMS) is None
