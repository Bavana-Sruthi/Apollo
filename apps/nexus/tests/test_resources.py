import threading
import time

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from engines.weaver.engine import Weaver
from services.fake_model import FakeModel
from services.llm import cancel
from services.resources import MODEL_RESERVES, MODEL_USES, Keeper, Memory, judge, read_memory
from services.settings import Settings

WORLD = "U-00001"
PLENTY = Memory(16000, 9000, 20000)


def test_reads_this_computer():
    memory = read_memory()
    assert 0 < memory.free < memory.total and memory.reservable > 0


@pytest.mark.parametrize("memory, loaded, before, level", [
    (PLENTY, False, "calm", "calm"),
    (Memory(16000, 1500, 20000), True, "calm", "tight"),
    (Memory(16000, 700, 20000), True, "calm", "critical"),
    (Memory(16000, 9000, 700), True, "calm", "tight"),
    (Memory(16000, 9000, 300), True, "calm", "critical"),  # nothing left to set aside, whatever is free
    (Memory(16000, 1700, 20000), True, "calm", "calm"),
    (Memory(16000, 1700, 20000), True, "tight", "tight"),  # not enough better to relax
    (Memory(16000, 2100, 20000), True, "tight", "calm"),
    (Memory(4000, 1100, 20000), True, "calm", "calm"),  # a small computer has a lower bar
])
def test_levels(memory, loaded, before, level):
    assert judge(memory, loaded, before) == level


@pytest.mark.parametrize("free", range(200, 6000, 150))
def test_unloading_does_not_look_like_recovery(free):
    loaded = Memory(16000, free, 20000)
    without = Memory(16000, free + MODEL_USES, 20000 + MODEL_RESERVES)
    level = judge(loaded, True)
    assert judge(without, False, level) == judge(loaded, True, level)


class Local(FakeModel):
    """A stand-in that can be in memory or not."""

    def __init__(self):
        self.here, self.long = True, True

    def loaded(self):
        return self.here

    def unload(self):
        self.here = False

    def linger(self, long):
        self.long = long


class Desk:
    ahead, held, busy = 2, False, False

    def hold(self, held):
        self.held = held

    def while_idle(self, act, after=0):
        if not self.busy:
            act()
        return not self.busy


def test_pressure_pauses_then_unloads_but_never_during_a_page():
    now = [PLENTY]
    desk, model = Desk(), Local()
    keeper = Keeper(desk, model, read=lambda: now[0])
    keeper.look()
    assert not desk.held and model.here and model.long
    now[0] = Memory(16000, 1400, 20000)
    keeper.look()
    assert desk.held and model.here and not model.long
    now[0], desk.busy = Memory(16000, 500, 20000), True
    keeper.look()
    assert model.here  # somebody is waiting for a page
    desk.busy = False
    keeper.look()
    assert not model.here and keeper.status()["level"] == "critical"
    now[0] = PLENTY
    keeper.look()
    assert not desk.held and model.long and keeper.status()["writing_ahead"]


def test_pressure_stops_a_page_being_written_ahead_but_not_one_asked_for(archive, database_url):
    guessing, let_go = threading.Event(), []

    class Slow(Local):
        def ask(self, *asked):
            stop = cancel.get()
            if stop is not None:
                guessing.set()
                let_go.append(stop.wait(10))
            return super().ask(*asked)

    settings = Settings(_env_file=None, database_url=database_url, prefetch_delay_seconds=0, page_format="html")
    with TestClient(create_app(settings, Slow())) as http:
        app = http.app
        app.state.keeper.close()
        app.state.desk.hold(False)  # whatever this computer is like right now
        go = lambda address: http.post(f"/universes/{WORLD}/visit", json={"address": address})  # noqa: E731
        go("dreambank.uni")
        assert guessing.wait(10)
        app.state.keeper.read = lambda: Memory(16000, 500, 20000)
        app.state.keeper.look()
        deadline = time.monotonic() + 5
        while app.state.desk.guess and time.monotonic() < deadline:
            time.sleep(0.02)
        assert let_go == [True] and app.state.desk.held
        assert go("insomnia.club").status_code == 200
        assert http.get("/health").json()["memory"]["level"] == "critical"
        time.sleep(0.3)
        assert app.state.desk.guess is None and len(let_go) == 1


def test_idle_work_and_pages_exclude_each_other(archive):
    from engines.weaver.desk import Desk as RealDesk
    desk = RealDesk(Weaver(archive, FakeModel()), 1)
    with desk.pen:
        assert not desk.while_idle(lambda: None)
    assert not desk.while_idle(lambda: None, after=60)
    assert desk.while_idle(lambda: None)
