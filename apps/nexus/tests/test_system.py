"""The back of the instrument: who may talk to it, settings, and letting go."""
import threading
import time

import pytest
from fastapi.testclient import TestClient

from api import main, system
from api.guard import policy
from api.main import create_app
from engines.genesis.engine import Silent
from services import instruments, safekeeping
from services.fake_model import FakeModel
from services.llm import Cancelled, let_go
from services.preferences import Kept, Preferences
from services.settings import Settings
from tests.test_genesis import seeker
from tests.test_local_model import GOOD, ask, local, ollama, said  # noqa: F401
from tests.test_words import rows

DREAMS = "U-00001"


def until(true, seconds=10):
    end = time.monotonic() + seconds
    while not (found := true()):
        assert time.monotonic() < end, "it did not happen"
        time.sleep(0.03)
    return found


@pytest.fixture
def interface(tmp_path):
    folder = tmp_path / "out"
    folder.mkdir()
    (folder / "index.html").write_text("<html><script>self.x=1</script><script src='/a.js'></script></html>", encoding="utf-8")
    (folder / "a.js").write_text("1", encoding="utf-8")
    return folder


@pytest.fixture
def options(database_url, interface, tmp_path):
    return {"_env_file": None, "database_url": database_url, "prefetch_pages": 0, "interface": interface, "backups": tmp_path / "shelf"}


@pytest.fixture
def http(archive, options):
    with TestClient(create_app(Settings(**options), FakeModel()), base_url="http://localhost:3000") as client:
        yield client


# Who may talk to it

@pytest.mark.parametrize("headers, status", [
    ({}, 200), ({"origin": "http://localhost:3000"}, 200), ({"origin": "http://localhost:3000", "host": "127.0.0.1:8000"}, 200), ({"host": "[::1]:3000"}, 200),
    ({"host": "evil.example"}, 421), ({"host": "localhost.evil.example:3000"}, 421), ({"host": "evil.example:3000", "origin": "http://evil.example:3000"}, 421), ({"host": ""}, 421),
    ({"origin": "https://evil.example"}, 403), ({"origin": "null"}, 403), ({"origin": "http://localhost:9999"}, 403), ({"origin": "https://localhost:3000"}, 403),
])
def test_only_this_computer_and_only_elsewhere(http, headers, status):
    assert http.get("/universes", headers=headers).status_code == status


@pytest.mark.parametrize("path", [f"/universes/{DREAMS}/unseal", f"/universes/{DREAMS}/listen", "/archive/backup", "/system/do/stop"])
def test_another_website_cannot_give_orders(http, path):
    assert http.post(path, headers={"sec-fetch-site": "cross-site"}).status_code == 403
    assert http.post(path, headers={"origin": "https://evil.example"}).status_code == 403


def test_what_is_too_large_is_not_read(http):
    assert http.post(f"/universes/{DREAMS}/visit", content=b"x" * (2 << 20), headers={"content-type": "application/json"}).status_code == 413

    def slowly():
        for _ in range(40):
            yield b"x" * (1 << 16)
    assert http.post(f"/universes/{DREAMS}/visit", content=slowly(), headers={"content-type": "application/json"}).status_code >= 400


def test_the_interface_is_served_and_may_do_little(http, interface):
    page = http.get("/")
    rule = page.headers["content-security-policy"]
    assert page.status_code == 200 and "self.x=1" in page.text and http.get("/a.js").text == "1"
    assert "default-src 'none'" in rule and "connect-src 'self'" in rule and "'unsafe-eval'" not in rule and "script-src 'self' 'sha256-" in rule and rule == policy(interface)
    assert "'unsafe-inline'" not in rule.split("style-src")[0] and page.headers["x-frame-options"] == "DENY" and page.headers["x-content-type-options"] == "nosniff"
    assert http.get("/universes").json()  # the API is not hidden by it
    for path in ("/../pyproject.toml", "/%2e%2e/pyproject.toml", "/..%5cpyproject.toml"):
        assert http.get(path).status_code == 404


# Settings

def test_settings_take_effect_and_are_kept(archive, options, ollama):  # noqa: F811
    model = local(archive, ollama)
    with TestClient(create_app(Settings(**options), model)) as http:
        assert http.get("/system").json()["changed"] == []
        now = http.post("/system/settings", json={"model": "other:1b", "inference": "cpu", "context": 2048, "idle_minutes": 3, "write_ahead": 4, "world_days": 7}).json()
        assert (now["model"], now["inference"], now["write_ahead"]) == ("other:1b", "cpu", 4)
        state = http.app.state
        assert state.desk.ahead == 4 and state.chronos.pace == 7 and state.desk.scribe
        ollama.answers = [said(GOOD)]
        ask(model)
        sent = ollama.asked[-1]
        assert sent["model"] == "other:1b" and sent["options"]["num_gpu"] == 0 and sent["options"]["num_ctx"] == 2048
        assert model.max_prompt_chars == (2048 - 768) * 3
        assert http.post("/system/settings", json={"write_ahead": 0}).json()["model"] == "other:1b" and state.desk.ahead == 0
    with TestClient(create_app(Settings(**options), FakeModel())) as http:  # tomorrow
        assert http.get("/system").json()["settings"]["world_days"] == 7
        assert http.post("/system/settings", json={"model": None, "world_days": None}).json()["world_days"] == 24
    rows(archive, "DELETE FROM preferences RETURNING 1")


@pytest.mark.parametrize("wrong", [{"model": "../../etc"}, {"model": "a b"}, {"context": 999}, {"inference": "tpu"}, {"write_ahead": 99}, {"nonsense": 1}, {"idle_minutes": 0}])
def test_settings_that_make_no_sense(http, wrong):
    assert http.post("/system/settings", json=wrong).status_code == 422


def test_settings_from_another_version_do_not_stop_it(archive):
    rows(archive, "INSERT INTO preferences VALUES ('context', '77'), ('gone', '1') ON CONFLICT DO NOTHING RETURNING 1")
    assert Kept(archive, Settings(_env_file=None)).read() == Preferences()
    rows(archive, "DELETE FROM preferences RETURNING 1")


def test_it_says_how_it_is(http):
    said_ = http.get("/system").json()
    assert said_["archive"]["universes"] == 1 and said_["computer"]["memory_mb"] and said_["nexus"]["memory_mb"] and said_["advice"]["settings"] and said_["supervised"] is False
    instruments.logging.getLogger("uvicorn.error").warning("a kettle")
    assert http.get("/system/log").json()["lines"][-1]["text"] == "a kettle"


@pytest.mark.parametrize("gpu, memory, expect", [(4096, 16000, ("auto", 2)), (2048, 16000, ("auto", 1)), (0, 16000, ("cpu", 0)), (0, 6000, ("cpu", 0))])
def test_advice_suits_the_computer(gpu, memory, expect):
    computer = {"gpu": gpu and {"total_mb": gpu}, "memory_mb": memory, "disk_free_bytes": 10**11}
    advice = instruments.advise(computer)
    assert (advice["settings"]["inference"], advice["settings"]["write_ahead"]) == expect and Preferences(**advice["settings"]) and advice["enough"] == (memory > 7500)


def test_it_ends_the_way_it_is_asked_to(http):
    assert http.post("/system/do/restart").status_code == 409  # nobody would start it again
    asked = []
    http.app.state.leave = asked.append
    for what in system.LEAVE:
        assert http.post(f"/system/do/{what}").status_code == 202
    assert asked == [75, 77, 76] or asked == list(system.LEAVE.values())
    assert http.post("/system/do/format-the-disk").status_code == 422
    assert http.post("/system/do/unload").json() == {"done": True}


# Fetching a model, with a stand-in for Ollama

class Shop:
    def __init__(self, problem=None):
        self.problem, self.go = problem, threading.Event()

    def pull(self, model, hear, stop):
        hear("pulling a", 5, 10)
        hear("pulling b", 1, 90)
        while not self.go.is_set() and not stop.is_set():
            time.sleep(0.01)
        if self.problem:
            raise self.problem

    def detail(self):
        return {}


def test_a_model_is_fetched_only_when_asked_for(http):
    assert http.post("/system/model/fetch", json={"model": "qwen3:4b"}).status_code == 400  # the stand-in has no shop
    shop = http.app.state.model.provider = Shop()
    for bad in ("big:cloud", "x-cloud"):
        assert http.post("/system/model/fetch", json={"model": bad}).status_code == 400
    assert http.get("/system").json()["fetching"] is None
    assert http.post("/system/model/fetch", json={"model": "qwen3:4b"}).status_code == 202
    now = until(lambda: (found := http.get("/system").json()["fetching"])["total_bytes"] == 100 and found)
    assert now["done_bytes"] == 6 and http.post("/system/model/fetch", json={"model": "qwen3:4b"}).status_code == 409
    http.post("/system/model/fetch/stop")
    until(lambda: http.get("/system").json()["fetching"]["state"] == "stopped")
    shop.problem = main.ModelProblem("offline", "No line.")
    shop.go.set()
    http.post("/system/model/fetch", json={"model": "qwen3:4b"})
    assert until(lambda: (found := http.get("/system").json()["fetching"])["state"] == "failed" and found)["problem"] == "No line."


# Letting go

class Slow(FakeModel):
    def __init__(self):
        self.begun, self.ended = threading.Event(), []

    def ask(self, purpose, system, prompt, shape):
        stop = let_go.get()
        if "slow.uni" in prompt and stop:
            self.begun.set()
            if stop.wait(10):
                self.ended.append(prompt)
                raise Cancelled
        return super().ask(purpose, system, prompt, shape)


def test_a_page_can_be_let_go(archive, options):
    model = Slow()
    with TestClient(create_app(Settings(**{**options, "visit_wait_seconds": 0.05}), model)) as http:
        at = f"/universes/{DREAMS}"
        assert http.post(f"{at}/visit", json={"address": "slow.uni"}).status_code == 202 and model.begun.wait(5)
        assert http.post(f"{at}/abandon", json={"address": "slow.uni"}).json() == {"abandoned": True}
        until(lambda: model.ended)
        until(lambda: http.app.state.desk.waiting == 0)
        assert http.post(f"{at}/abandon", json={"address": "slow.uni"}).json() == {"abandoned": False} and not archive.page(DREAMS, "slow.uni")
        until(lambda: http.post(f"{at}/visit", json={"address": "dreambank.uni"}).status_code == 200)  # the next one is not held up
        model.begun.clear()
        assert http.post(f"{at}/visit", json={"address": "slow.uni"}).status_code == 202 and model.begun.wait(5)  # and it can be asked for again


# Bookmarks and suggestions

def test_bookmarks_and_suggestions(http, archive):
    at = f"/universes/{DREAMS}"
    http.post(f"{at}/visit", json={"address": "sleepedia.uni"})
    http.post(f"{at}/search", json={"query": "100% sleep_"})
    assert [one["address"] for one in http.post(f"{at}/bookmarks", json={"address": "https://Sleepedia.uni/"}).json()] == ["sleepedia.uni"]
    assert http.get(f"{at}/bookmarks").json()[0]["title"] == "Placeholder for sleepedia.uni"
    found = http.get(f"{at}/suggestions", params={"typed": "slee"}).json()
    assert found[0] == {"kind": "bookmark", "what": "sleepedia.uni", "title": "Placeholder for sleepedia.uni"} and {"kind": "search", "what": "100% sleep_", "title": ""} in found
    assert [one["what"] for one in http.get(f"{at}/suggestions", params={"typed": "0% "}).json()] == ["100% sleep_"]
    assert http.get(f"{at}/suggestions", params={"typed": "%%%"}).json() == [] and http.get(f"{at}/suggestions", params={"typed": "'; DROP TABLE x"}).json() == []
    assert 5 <= len(http.get(f"{at}/suggestions").json()) <= 8
    assert http.post(f"{at}/bookmarks", json={"address": "sleepedia.uni", "kept": False}).json() == [] and http.post(f"{at}/bookmarks", json={"address": "not an address"}).status_code == 400


# A signal that was lost

def test_a_lost_signal_is_taken_up_where_it_was(archive):
    genesis = seeker(archive)
    signal = genesis.seek("a wet place", "U-12121")
    through = {}
    for stage in ("ground", "order"):
        through[stage] = genesis._stage(stage, main_place(signal), "a wet place", through)
    archive.keep_reading(signal["id"], through)
    archive.end_signal(signal["id"], "lost", "It broke up.")
    again = genesis.seek("a wet place", "U-12121")  # tuning to it once more is enough
    assert again["id"] == signal["id"] and again["seed"] == signal["seed"] and again["found"] == through and again["tries"] == 1
    with pytest.raises(Silent):
        genesis.again(signal["id"])  # it is not lost now
    archive.end_signal(signal["id"], "lost", "Again.")
    twice = genesis.again(signal["id"])
    assert list(twice["found"]) == ["ground"] and twice["tries"] == 2  # what the failing stage was built on goes as well
    place = genesis.find(twice)
    assert archive.universe(place)["seed"] == signal["seed"] and archive.universe(place)["name"] == through["ground"]["name"]
    archive.end_signal(signal["id"], "found")
    with pytest.raises(Silent):
        genesis.again(signal["id"])


def main_place(signal):
    from engines.genesis.coordinates import locate
    return locate(signal["seed"])


def test_an_archive_through_the_interface(http, archive):
    http.post(f"/universes/{DREAMS}/visit", json={"address": "dreambank.uni"})
    made = http.post("/archive/backup").json()
    assert [one["name"] for one in http.get("/archive").json()["backups"]] == [made["name"]]
    assert http.post("/archive/check", json={"name": made["name"]}).json()["pages"] == 1
    http.post(f"/universes/{DREAMS}/visit", json={"address": "nightmarket.uni"})
    assert http.post("/archive/restore", json={"name": made["name"], "confirm": "yes"}).status_code == 400 and len(http.get(f"/universes/{DREAMS}/history").json()) == 2
    certain = {"name": made["name"], "confirm": made["name"]}
    # Somebody else, which is this test, is using the database, so it is left as it is, and stays open.
    busy = http.post("/archive/restore", json=certain)
    assert busy.status_code == 422 and "Another program" in busy.json()["message"] and len(http.get(f"/universes/{DREAMS}/history").json()) == 2
    archive.pool.close()
    # Tests before this one may have left an archive open. This database is only theirs, so it can be cleared of everybody but the application.
    with safekeeping._keeper(archive.url) as server:
        server.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE datname = %s AND application_name <> %s",
                       (safekeeping.conninfo_to_dict(archive.url)["dbname"], http.app.state.kept.archive.mark))
    restored = http.post("/archive/restore", json=certain)
    assert restored.status_code == 200, restored.text
    done = restored.json()
    assert len(http.get(f"/universes/{DREAMS}/history").json()) == 1 and [one["name"] for one in http.get("/archive").json()["set_aside"]] == [done["set_aside"]]
    assert http.post(f"/universes/{DREAMS}/visit", json={"address": "nightmarket.uni"}).status_code == 200  # everything goes on
    for path, name in (("/archive/set-aside/remove", done["set_aside"]), ("/archive/backups/remove", made["name"])):
        assert http.post(path, json={"name": name, "confirm": ""}).status_code == 400 and http.post(path, json={"name": name, "confirm": name}).status_code == 200
    assert http.post("/archive/set-aside/remove", json={"name": "postgres", "confirm": "postgres"}).status_code == 404
    parcel = http.get(f"/universes/{DREAMS}/export")
    assert parcel.status_code == 200 and "U-00001.elsewhere" in parcel.headers["content-disposition"]
    again = http.post("/archive/import", content=parcel.content)
    assert again.status_code == 409 and "here already" in again.json()["message"] and http.post("/archive/import", content=b"nonsense").status_code == 422


def test_a_signal_that_breaks_up_once_is_nobodys_business(archive, options):
    from engines.genesis import survey

    class Unlucky(FakeModel):
        asked: list = []
        bad = 2  # answers about the past that are no good: one stage gives up after two

        def ask(self, purpose, system, prompt, shape):
            answer, name = super().ask(purpose, system, prompt, shape)
            self.asked.append(shape.__name__)
            if shape is survey.Past and self.bad:
                self.bad -= 1
                answer = answer.model_copy(update={"events": []})
            return answer, name

    model = Unlucky()
    with TestClient(create_app(Settings(**options), model), base_url="http://localhost") as http:
        signal = http.post("/signals", json={"wish": "somewhere"}).json()
        states = set()
        found = until(lambda: states.add((now := http.get(f"/signals/{signal['id']}").json())["state"]) or now["state"] != "seeking" and now)
        assert found["state"] == "found" and "lost" not in states and model.asked.count("Ground") == 1  # what had come through was kept
        model.bad = 99
        signal = http.post("/signals", json={"wish": "somewhere else"}).json()
        until(lambda: http.get(f"/signals/{signal['id']}").json()["state"] == "lost")  # but it does not go on for ever
        model.bad = 0
        assert http.post(f"/signals/{signal['id']}/again").status_code == 202
        until(lambda: http.get(f"/signals/{signal['id']}").json()["state"] == "found")


def test_a_line_that_is_written_twice_is_shown_once(archive):
    from engines.weaver.engine import Weaver
    from tests.test_words import Writer, words

    draft = words()
    draft.blocks[0].lines = ["Fog delivery delays cost us. Must be precise or lose trade.", "Fog delivery delays cost us. Must be precise, or lose trade!", "Yes.", "Yes."]
    page, _ = Weaver(archive, Writer(draft), "content").visit(archive.universe(DREAMS), "dreambank.uni")
    assert page["html"].count("Fog delivery delays") == 1 and page["html"].count("Yes.") == 2
