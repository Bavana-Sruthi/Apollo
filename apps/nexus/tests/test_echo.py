"""People: who can be found, what they know, what they say, and what is kept of it."""
import json
import re
import threading

import psycopg
import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from engines.echo import prompts
from engines.echo.engine import RECENT, UNSUMMARIZED, Echo, Nobody
from engines.echo.knowledge import acquaint, recall
from engines.weaver.engine import Weaver
from models.people import Persona, Recollection
from services.fake_model import FakeModel
from services.llm import LanguageModel, ModelProblem, Reply, unwrap
from services.settings import Settings
from tests.test_genesis import discover
from tests.test_oracle import Topics, Wordless
from tests.test_words import Writer, rows, until, words

DREAMS = "U-00001"


class Talker(FakeModel):
    """Says what it is told to, and remembers what it was asked."""

    def __init__(self, *said, **persona):
        self.said, self.persona, self.prompts, self.systems, self.cast = list(said), persona, [], [], []

    def tell(self, purpose, system, prompt):
        assert purpose == "echo"
        self.prompts.append(prompt)
        self.systems.append(system)
        text = self.said.pop(0) if self.said else "I see."
        yield from (text[at:at + 7] for at in range(0, len(text), 7))

    def ask(self, purpose, system, prompt, shape):
        answer, name = super().ask(purpose, system, prompt, shape)
        if shape is Persona:
            self.cast.append(prompt)
            answer = Persona.model_validate({**answer.model_dump(), **self.persona})
        return answer, name


@pytest.fixture
def dreams(archive):
    return archive.universe(DREAMS)


@pytest.fixture
def page(archive, dreams):
    """The bank's front page, which names three people and has two posters."""
    return Weaver(archive, Writer(words("Ask Basil Threnody or Dr. Imre Halloway. Odalys Venn banks here.")), "content").visit(dreams, "dreambank.uni")[0]


def echo(archive, model=None, meaning=None):
    return Echo(archive, model or Talker(), meaning or Topics())


def write(one, universe, person, text, signed=""):
    heard = []
    one.archive.add_message(universe["id"], person["id"], True, text, signed)
    return one.answer(universe, person["id"], heard.append), heard


# Finding people

def test_a_page_leads_to_people(archive, dreams, page):
    found = {one["name"]: one for one in echo(archive).around(dreams, page)["people"]}
    assert set(found) == {None, "Basil Threnody", "Dr. Imre Halloway", "Odalys Venn", "Ada", "Moth"}
    assert found[None]["medium"] == "portal" and found["Basil Threnody"]["medium"] == "letter" and found["Ada"]["medium"] == "message"
    assert "died in 2140" in found["Dr. Imre Halloway"]["silent"] and "asleep" in found["Odalys Venn"]["silent"]


def test_somebody_stays_who_they_are(archive, dreams, page):
    model = Talker()
    one = echo(archive, model).meet(dreams, page, None)
    again = echo(archive, Talker(name="Somebody Else")).meet(dreams, page, None)
    assert one == again and one["keeper"] and one["colours"] and len(model.cast) == 1
    person = archive.inhabitant(DREAMS, one["id"])
    assert (person["persona"]["temper"], person["persona"]["manner"]) == prompts.bearing(DREAMS, "dreambank.uni")
    assert "persona" not in one and "opinions" not in json.dumps(one)  # that is for the visitor to find out
    assert [found["name"] for found in echo(archive).around(dreams, page)["people"]][0] == one["name"]


def test_people_of_the_canon_keep_their_work(archive, dreams, page):
    basil = echo(archive, Talker(name="Wrong", occupation="Wrong")).meet(dreams, page, "Basil Threnody")
    assert basil["name"] == "Basil Threnody" and basil["occupation"].startswith("Nightmare broker") and not basil["keeper"]


def test_nobody_is_two_people(archive, dreams, page):
    one = echo(archive, Talker(name="Basil Threnody")).meet(dreams, page, None)  # and again, and again
    assert one["name"] not in {person["name"] for person in dreams["genesis"]["people"]}


@pytest.mark.parametrize("name", ["Odalys Venn", "Dr. Imre Halloway", "Prudence Akintola", "Robert'); --"])
def test_some_cannot_be_written_to(archive, dreams, page, name):
    with pytest.raises(Nobody):
        echo(archive).meet(dreams, page, name)
    assert archive.inhabitants(DREAMS) == []


def test_ties_go_both_ways(archive, dreams, page):
    tie = {"name": "Basil Threnody", "relation": "old rival", "feeling": "Owes me a kettle."}
    model = Talker()
    one = echo(archive, Talker(ties=[tie, {**tie, "name": "Nobody Known"}])).meet(dreams, page, None)
    assert [t["name"] for t in archive.ties(DREAMS, one["id"])] == ["Basil Threnody"]
    echo(archive, model).meet(dreams, page, "Basil Threnody")
    assert "old rival" in model.cast[0] and "Owes me a kettle." in model.cast[0]


# What they know

def person_who(archive, dreams, page, **persona):
    one = echo(archive, Talker(**persona)).meet(dreams, page, None)
    return archive.inhabitant(DREAMS, one["id"])


def test_nobody_knows_everything(archive, dreams, page):
    person = person_who(archive, dreams, page)
    one = echo(archive)
    write(one, dreams, person, "Hello there.")
    known = {fact["statement"]: fact["how"] for fact in archive.acquaintance(DREAMS, person["id"])}
    assert len(known) == len(archive.known_facts(DREAMS))
    assert known["A loaf of bread costs about đ3."] == "sure"
    assert {"sure", "heard", "unknown"} == set(known.values()) and list(known.values()).count("unknown") > len(known) / 2


def test_what_they_do_not_know_never_reaches_them(archive, dreams, page):
    person, model = person_who(archive, dreams, page), Talker("One.", "Two.")
    write(echo(archive), dreams, person, "Hello.")
    with archive.pool.connection() as db:
        db.execute("UPDATE acquaintance a SET how = 'unknown' FROM facts f WHERE f.id = a.fact_id AND f.subject = 'lull rate'")
    write(echo(archive, model), dreams, person, "What is the lull rate?")
    assert "2.25" not in model.prompts[0] and "no knowledge of" in model.prompts[0]
    with archive.pool.connection() as db:
        db.execute("UPDATE acquaintance a SET how = 'heard' FROM facts f WHERE f.id = a.fact_id AND f.subject = 'lull rate'")
    write(echo(archive, model), dreams, person, "What is the lull rate?")
    assert "2.25" in model.prompts[1].split("You have heard, but are not sure:")[1] and "no knowledge of" not in model.prompts[1]


def test_what_they_know_does_not_change(archive, dreams, page):
    person = person_who(archive, dreams, page)
    fact = {"id": 1, "attribute": "x", "page_id": 5, "site_id": 0}
    how = [acquaint(person, {"id": person["site_id"], "name": "Bank", "description": "A bank."}, {**fact, "statement": f"The bell of {n} rang."}, Wordless())
           for n in range(200)]
    assert how == [acquaint(person, {"id": person["site_id"], "name": "Bank", "description": "A bank."}, {**fact, "statement": f"The bell of {n} rang."}, Wordless())
                   for n in range(200)]
    assert 10 < how.count("heard") < 60
    person["persona"]["ignorant_of"] = ["bell"]
    assert acquaint(person, {"id": 9, "name": "Bank", "description": "A bank."}, {**fact, "statement": "The bell of 3 rang."}, Wordless()) == "unknown"


def test_their_own_life_is_not_a_blank():
    facts = [{"statement": "Coffee is controlled.", "how": "unknown"}]
    assert recall(facts, "Where is the coffee?", "", Topics())[1]
    assert not recall(facts, "Where is the coffee?", "Sells coffee.", Topics())[1]


def test_they_can_look_things_up_on_their_own_site(archive, dreams, page):
    person, model = person_who(archive, dreams, page), Talker()
    write(echo(archive, model), dreams, person, "When do you open on Monday?")
    assert "On your own site it says" in model.prompts[0] and "20:00" in model.prompts[0]
    basil = echo(archive).meet(dreams, page, "Basil Threnody")
    write(echo(archive, model), dreams, basil, "When do they open on Monday?")
    assert "On your own site it says" not in model.prompts[1]


# What they say

def test_an_answer_is_heard_as_it_is_written(archive, dreams, page):
    person = person_who(archive, dreams, page)
    done, heard = write(echo(archive, Talker("No. Certainly not! I have a cold, Dr. Moss says")), dreams, person, "Come out?")
    assert heard[:2] == ["No. ", "Certainly not! "] and "".join(heard) == done["text"] and done["signed"] == person["name"]


@pytest.mark.parametrize("said, kept", [
    ("I am tired. Synthetic dreams are sold here. Good night.", "I am tired. Good night."),  # a law
    ("I am tired. Feel free to write again! Good night.", "I am tired. Good night."),
    ("I am tired. I am tired. Good night.", "I am tired. Good night."),
    ("Placeholder HDson: I am tired.", "I am tired."),
    ("The shop assistant is asleep.", "The shop assistant is asleep."),
])
def test_what_cannot_be_said_is_left_out(archive, dreams, page, said, kept):
    person = person_who(archive, dreams, page, name="Placeholder HDson")
    assert write(echo(archive, Talker(said)), dreams, person, "How are you?")[0]["text"] == kept


def test_nobody_gets_stuck_on_a_phrase(archive, dreams, page):
    person = person_who(archive, dreams, page)
    one = echo(archive, model := Talker("Rain again. Stay safe.", "The boat is late. Stay safe.", "The rain came again.",
                                         "Stay safe.", "Go in peace.", "Stay safe.", "Stay safe."))
    assert write(one, dreams, person, "Hello.")[0]["text"] == "Rain again. Stay safe."
    assert write(one, dreams, person, "Any news?")[0]["text"] == "The boat is late."
    assert write(one, dreams, person, "Is there rain?")[0]["text"] == "The rain came again."  # because it was asked
    assert write(one, dreams, person, "Goodbye.")[0]["text"] == "Go in peace." and "write something else" in model.prompts[-1]
    assert write(one, dreams, person, "Goodbye!")[0]["text"] == "Stay safe."  # better than nothing


def test_nobody_answers_with_the_visitors_words(archive, dreams, page):
    person = person_who(archive, dreams, page)
    one = echo(archive, Talker("The tram was late and I keep bees on the wall. Good for me.", "You keep bees on the wall."))
    assert write(one, dreams, person, "I keep bees on the wall.")[0]["text"] == "Good for me."
    assert write(one, dreams, person, "What do I keep?")[0]["text"] == "You keep bees on the wall."


def test_they_do_not_know_they_are_written(archive, dreams, page):
    person = person_who(archive, dreams, page)
    done, heard = write(echo(archive, Talker("As an AI, I cannot say.", "Say what?")), dreams, person, "Who are you?")
    assert done["text"] == "Say what?" and heard == ["Say what?"]
    assert write(echo(archive, Talker("I do not know what an AI is.")), dreams, person, "Are you an AI?")[0]["text"] == "I do not know what an AI is."
    assert write(echo(archive, Talker("Yes, I am an AI.", "Hm.")), dreams, person, "Are you an AI?")[0]["text"] == "Hm."
    with pytest.raises(ModelProblem):
        write(echo(archive, Talker("I am an AI.", "I'm just a language model.")), dreams, person, "Truly?")


def test_nothing_they_say_becomes_canon(archive, dreams, page):
    person = person_who(archive, dreams, page)
    def world():
        return rows(archive, "SELECT (SELECT md5(string_agg(f::text, '' ORDER BY id)) FROM facts f) f, (SELECT count(*) FROM pages) p, "  # noqa: E306
                             "(SELECT count(*) FROM sites) s, (SELECT count(*) FROM findings) i")
    before, model = world(), Writer()
    write(echo(archive, Talker("The lull rate is 9 percent. Zanzibar owns the bank.")), dreams, person, "News?")
    assert world() == before
    Weaver(archive, model, "content").visit(dreams, "dreambank.uni/news")
    assert "Zanzibar" not in model.prompts[0]


# Remembering

def test_long_correspondence_is_summed_up(archive, dreams, page):
    person, model = person_who(archive, dreams, page), Talker(*(f"Answer {n}." for n in range(30)))
    one = echo(archive, model)
    for n in range(UNSUMMARIZED // 2):
        write(one, dreams, person, f"Letter {n}.")
        assert not one.settle(dreams, person["id"])
    write(one, dreams, person, "One more.")
    assert one.settle(dreams, person["id"]) and not one.settle(dreams, person["id"])
    after = archive.inhabitant(DREAMS, person["id"])
    assert after["summary"] == "They wrote to each other." and archive.memories(DREAMS, person["id"]) == ["The visitor will write often."]
    write(one, dreams, person, "Still there?")
    assert "They wrote to each other." in model.prompts[-1] and "The visitor will write often." in model.prompts[-1]
    assert "Letter 0." not in model.prompts[-1] and "One more." in model.prompts[-1]
    assert len(archive.messages(DREAMS, person["id"])) == UNSUMMARIZED + 4 and RECENT < UNSUMMARIZED  # and nothing is lost


def test_they_know_who_is_writing(archive, dreams, page):
    person, model = person_who(archive, dreams, page), Talker()
    one = echo(archive, model)
    write(one, dreams, person, "My name is Ilse Marr. I keep bees on the wall. I am sorry for asking. Am I late? The tram was late. I keep bees on the wall.")
    assert archive.memories(DREAMS, person["id"]) == ['"I keep bees on the wall."', '"My name is Ilse Marr."']
    write(one, dreams, person, "I live by the sea now, so what? I live by the sea.")
    assert archive.memories(DREAMS, person["id"])[0] == '"I live by the sea."'
    write(one, dreams, person, "Who am I?")
    assert "It is Ilse Marr." in model.prompts[-1] and "Ilse Marr now writes" in model.prompts[-1] and "I keep bees" in model.prompts[-1]
    write(one, dreams, person, "And now?", "Tove")
    assert "Tove now writes" in model.prompts[-1]


def test_nobody_is_shown_half_a_word():
    assert prompts._short("One two. Three four five.", 14) == "One two."
    assert prompts._short("One two three four", 12) == "One two…" and prompts._short("Short.", 12) == "Short."


def test_a_prompt_fits_the_model(archive, dreams, page):
    long = "x" * 140
    person = person_who(archive, dreams, page, ignorant_of=["opera", "bells"], opinions=[{"about": "y" * 90, "view": long}] * 3, wants=long, detail=long,
                        ties=[{"name": "Basil Threnody", "relation": "z" * 90, "feeling": long}])
    archive.keep_memories(DREAMS, person["id"], "s" * 420, 1, [long] * 9)
    model = Talker(*["w" * 1000 + "." for _ in range(9)])
    for _ in range(4):
        write(echo(archive, model), dreams, person, ("coffee " * 200) + "?", "S" * 60)
    assert len(model.prompts[-1]) + len(model.systems[-1]) < 4096 * 7 // 8 * 3  # characters; what is left of the context


# The model is shared

def test_an_answer_goes_before_writing_ahead_and_is_never_unloaded(archive, dreams, page):
    from engines.echo.post import Post
    from engines.weaver.desk import Desk, Guess

    desk, during = Desk(Weaver(archive, Talker(), "content"), 1), {}
    person = person_who(archive, dreams, page)

    class Watched(Talker):
        def tell(self, *asked):
            during.update(unloaded=desk.while_idle(lambda: None), guess_stopped=desk.stop_guess.is_set())
            yield "Yes."

    desk.guess = Guess(dreams, "sleepedia.uni", None)
    assert "done" in list(Post(echo(archive, Watched()), desk.turn).send(dreams, person, "Hello.", ""))[-1]
    assert during == {"unloaded": False, "guess_stopped": True}
    until(lambda: desk.while_idle(lambda: None))


# Universes

def test_people_belong_to_one_universe(archive, dreams, page):
    other = discover(archive, place="U-20431")
    there = Weaver(archive, Writer(words(title="Hall")), "content").visit(other, other["entry_address"])[0]
    here, away = echo(archive).meet(dreams, page, None), echo(archive).meet(other, there, None)
    write(echo(archive), other, away, "Hello.")
    assert [p["id"] for p in archive.inhabitants(DREAMS)] == [here["id"]] and archive.inhabitant(DREAMS, away["id"]) is None
    assert archive.messages(DREAMS, away["id"]) == [] and archive.acquaintance(DREAMS, away["id"]) == []
    assert not {f["statement"] for f in archive.acquaintance(other["id"], away["id"])} & {f["statement"] for f in archive.known_facts(DREAMS)}
    with archive.pool.connection() as db:
        fact = db.execute("SELECT id FROM facts WHERE universe_id = %s LIMIT 1", (DREAMS,)).fetchone()["id"]
    for statement in (f"INSERT INTO acquaintance VALUES ('{other['id']}', {away['id']}, {fact}, 'sure') RETURNING 1",
                      f"INSERT INTO messages (universe_id, inhabitant_id, from_visitor, text) VALUES ('{DREAMS}', {away['id']}, true, 'x') RETURNING 1",
                      f"INSERT INTO memories (universe_id, inhabitant_id, text) VALUES ('{DREAMS}', {away['id']}, 'x') RETURNING 1"):
        with pytest.raises(psycopg.errors.ForeignKeyViolation):
            rows(archive, statement)


# Over HTTP

def lines(answer):
    return [json.loads(line) for line in answer.text.splitlines()]


def test_over_http(archive, database_url):
    settings = Settings(_env_file=None, database_url=database_url, prefetch_pages=0)
    with TestClient(create_app(settings, FakeModel())) as client:
        at = f"/universes/{DREAMS}"
        assert client.get(f"{at}/people", params={"address": "dreambank.uni"}).status_code == 404  # nobody has been there
        client.post(f"{at}/visit", json={"address": "dreambank.uni"})
        assert client.get(f"{at}/people", params={"address": "dreambank.uni"}).json()["people"][0]["name"] is None
        person = client.post(f"{at}/inhabitants", json={"address": "dreambank.uni"}).json()
        assert client.post(f"{at}/inhabitants", json={"address": "dreambank.uni", "name": "Nobody"}).json()["code"] == "nobody"
        said = lines(client.post(f"{at}/inhabitants/{person['id']}/messages", json={"text": " Hello. ", "signed": "Ilse"}))
        assert said[0]["kept"]["text"] == "Hello." and said[-1]["done"]["text"] == "".join(line.get("piece", "") for line in said).strip()
        assert lines(client.post(f"{at}/inhabitants/{person['id']}/messages", json={}))[-1]["problem"]["code"] == "nobody"  # nothing to answer
        assert client.get("/universes/U-00001/inhabitants/999").status_code == 404
        assert client.get(f"{at}/inhabitants").json()[0]["unanswered"] is False
    with TestClient(create_app(settings, FakeModel())) as client:  # and tomorrow
        found = client.get(f"{at}/inhabitants/{person['id']}").json()
        assert [m["from_visitor"] for m in found["messages"]] == [True, False] and found["name"] == person["name"]


def test_an_answer_that_failed_can_be_asked_for_again(archive, database_url):
    class Moody(FakeModel):
        well = False

        def tell(self, *asked):
            if not self.well:
                raise ModelProblem("offline", "Away.")
            yield from super().tell(*asked)

    model = Moody()
    with TestClient(create_app(Settings(_env_file=None, database_url=database_url, prefetch_pages=0), model)) as client:
        client.post(f"/universes/{DREAMS}/visit", json={"address": "dreambank.uni"})
        at = f"/universes/{DREAMS}/inhabitants"
        person = client.post(at, json={"address": "dreambank.uni"}).json()
        assert lines(client.post(f"{at}/{person['id']}/messages", json={"text": "Hello."}))[-1]["problem"]["code"] == "offline"
        assert client.get(at).json()[0]["unanswered"] is True
        model.well = True
        assert "You wrote: Hello." in lines(client.post(f"{at}/{person['id']}/messages", json={}))[-1]["done"]["text"]
        assert len(client.get(f"{at}/{person['id']}").json()["messages"]) == 2


def test_one_answer_at_a_time_from_each(archive, database_url):
    slow = threading.Event()

    class Slow(FakeModel):
        def tell(self, *asked):
            slow.wait(5)
            yield from super().tell(*asked)

    app = create_app(Settings(_env_file=None, database_url=database_url, prefetch_pages=0), Slow())
    with TestClient(app) as client:
        client.post(f"/universes/{DREAMS}/visit", json={"address": "dreambank.uni"})
        person = client.post(f"/universes/{DREAMS}/inhabitants", json={"address": "dreambank.uni"}).json()
        universe = archive.universe(DREAMS)
        first = app.state.post.send(universe, person, "One.", "")
        assert "kept" in next(first)
        assert [line["problem"]["code"] for line in app.state.post.send(universe, person, "Two.", "")] == ["busy"]
        slow.set()
        assert "done" in list(first)[-1]
        assert "done" in list(app.state.post.send(universe, person, "Three.", ""))[-1]
        assert [m["text"] for m in archive.messages(DREAMS, person["id"]) if m["from_visitor"]] == ["One.", "Three."]


# Text out of JSON, while it arrives

@pytest.mark.parametrize("text", ['Plain.', 'A "quote", a \\ and\na line.', "đ40, naïve ☃ 🎐 \u2028", "", "tab\tand /slash/"])
@pytest.mark.parametrize("ascii_only", [True, False])
@pytest.mark.parametrize("size", [1, 3, 50])
def test_unwrapping(text, ascii_only, size):
    raw = json.dumps({"words": text}, ensure_ascii=ascii_only)
    assert "".join(unwrap(iter([raw[at:at + size] for at in range(0, len(raw), size)]))) == text


def test_running_out_of_room_keeps_what_was_said(archive):
    class Endless:
        paid, max_prompt_chars = False, None

        def stream(self, request):
            yield '{"words": "One thing. And ano'
            yield Reply("m", 1, 1, problem=ModelProblem("bad_answer", "cut", retry=True))

    model = LanguageModel(Endless(), archive, 1, 0)
    assert "".join(model.tell("echo", "", "")) == "One thing. And ano" and model.cut_off
