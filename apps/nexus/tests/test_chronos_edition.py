"""More can happen in universes that begin now, and nothing changes in those that began before."""
import json
from collections import Counter

import pytest

from engines.chronos import simulate
from engines.chronos.engine import Chronos
from engines.chronos.kinds import LATER, MORE
from services.fake_model import FakeModel
from tests.test_chronos import YEAR, place_of, scratch  # noqa: F401
from tests.test_words import rows

NEW = {kind.__name__ for kinds in LATER.values() for kind in kinds}


def lived(place, days, edition):
    state = simulate.start(place, edition)
    return list(simulate.run(place, state, days)), state


def test_an_old_universe_goes_on_as_it_began(archive, scratch):  # noqa: F811
    place = place_of(archive, scratch)
    events, state = lived(place, 40 * YEAR, 1)
    assert not NEW & {event["kind"] for event in events} and "edition" not in state
    added = {item for pool in MORE.values() for item in pool} - {item for pool in ("",) for item in pool}
    assert len(added) > 200


def test_a_new_one_has_more_in_it_and_is_the_same_every_time(archive, scratch):  # noqa: F811
    place = place_of(archive, scratch)
    events, state = lived(place, 40 * YEAR, 2)
    kinds, before = Counter(event["kind"] for event in events), Counter(event["kind"] for event in lived(place, 40 * YEAR, 1)[0])
    assert len(NEW & set(kinds)) >= 8 and len(kinds) > len(before) and max(kinds.values()) <= max(before.values()) + 30
    assert events == lived(place, 40 * YEAR, 2)[0]
    told = simulate.replay(place, json.loads(json.dumps(events)))
    assert all(told[key] == state[key] for key in told if key not in ("queue", "day"))
    day_by_day, once_more = [], simulate.start(place, 2)
    for day in range(0, 1200, 7):
        day_by_day += simulate.run(place, once_more, day)
    assert day_by_day == [event for event in events if event["day"] <= 1197]
    assert all("None" not in event["statement"] and event["statement"].endswith(".") for event in events if event["weight"])


@pytest.mark.parametrize("edition", [1, 2])
def test_both_can_be_worked_out_again(archive, scratch, edition):  # noqa: F811
    chronos, universe = Chronos(archive, FakeModel()), archive.universe(scratch["id"])
    archive.add_clock(universe["id"], simulate.start(chronos.setting(universe), edition), False, 24, chronos.clock())
    chronos.set(universe, skip=900)
    assert chronos.verify(universe) == {"events": len(rows(archive, "SELECT 1 FROM happenings")), "from_events": True, "from_seed": True}
