"""Mysteries of every shape: that each can be solved, says no more than it has to, and reads only one way."""
import json
from collections import Counter

import pytest

from benchmarks import visitor
from engines.anomaly import mystery, puzzles
from engines.anomaly.engine import question
from engines.chronos.world import Dice
from tests.test_anomaly import FOUND


def faces():
    out = []
    for n, row in enumerate(FOUND):
        g = row["genesis"]
        out.append({"id": row["universe"], "seed": n, "people": [p["name"] for p in g["people"]], "sites": [f"{w}.w{n}x" for w in ("a", "b", "c", "d")],
                    "institutions": [i["name"] for i in g["institutions"]], "laws": " ".join(g["laws"])})
    return [face for face in out if mystery.eligible(face)]


def made_of(shapes, count, start=1):
    out = []
    for number in range(start, start + count):
        some = puzzles.shuffled(Dice(number), faces(), "some")[:2 + number % 2]
        made = mystery.compose(5, number, some, lambda _: False, shapes=shapes)
        assert made and made == mystery.compose(5, number, some, lambda _: False, shapes=shapes)
        out.append((made, {face["id"]: face for face in some}))
    return out


@pytest.mark.parametrize("shape", mystery.SHAPES, ids="-".join)
def test_every_shape_can_be_solved(shape):
    for made, around in made_of((shape,), 12):
        assert [stage["kind"] for stage in made["stages"]] == [shape[0], shape[1], "figures"] and mystery.flaws(made, around) == []
        found, drawn = mystery.explore(made)
        assert sorted(found) == list(range(len(made["clues"]))) and drawn == 3
        read = " ".join(clue["said"] for clue in made["clues"] if clue["stage"] == 2)
        assert visitor.figures(read) == made["hidden"] and made["hidden"] not in json.dumps([mystery.told(clue) for clue in made["clues"]])
        assert any(clue["constraint"][0] == "tried" for clue in made["clues"]) is (shape[2] == "tried")
        for stage in (0, 1):
            assert made["stages"][stage]["answer"] not in question(made, stage)


def test_chance_makes_all_of_them():
    shapes = Counter((made["stages"][0]["kind"], made["stages"][1]["kind"], any(clue["constraint"][0] == "tried" for clue in made["clues"])) for made, _ in made_of(mystery.SHAPES, 70))
    assert len(shapes) == 8 and min(shapes.values()) >= 2


@pytest.mark.parametrize("seed", range(10))
def test_testimonies_and_tables_have_one_answer(seed):
    dice = Dice(seed)
    liar, seats = (dice.roll(4, "a"), dice.roll(4, "b")), (0, *(1 + n for n in puzzles.shuffled(dice, range(3), "s")))
    for kind, space, case, ask in (("testimony", puzzles.testimonies(4), liar, lambda one: one[1]), ("table", puzzles.tables(4), seats, lambda one: puzzles.across(one, 1))):
        said = puzzles.settle(dice, kind, lambda: space, case, kind, ask, 2, 5)
        assert all(puzzles.holds(one, case) for one in said) and puzzles.answers(space, said, ask) == {ask(case)}
        for without in said:
            assert puzzles.answers(space, [one for one in said if one is not without], ask) != {ask(case)}


def test_who_lies_says_nothing_true():
    case = (2, 0)  # the third lies, and it is the first
    assert puzzles.holds(["says is", 1, 0], case) and not puzzles.holds(["says is", 2, 0], case) and puzzles.holds(["says is", 2, 3], case)
    assert puzzles.holds(["says lies", 0, 2], case) and puzzles.holds(["says lies", 2, 0], case) and not puzzles.holds(["says honest", 0, 2], case)
    assert not puzzles.holds(["says lies", 2, 2], case)


def test_what_was_tried():
    assert puzzles._tried((4, 0, 2, 1, 7), [4, 2, 0, 0, 7]) == (2, 2) and puzzles._tried((1, 1, 2, 3, 4), [1, 5, 1, 1, 9]) == (1, 1)
    assert puzzles.say(["tried", 4, 0, 2, 1, 7, 2, 1], {}) == "Somebody has tried 4 0 2 1 7. Two were right and in their place, and one was right but in another place."
    assert puzzles.say(["tried", 4, 0, 2, 1, 7, 0, 3], {}) == "Somebody has tried 4 0 2 1 7. None were right and in their place, and three were right but in another place."


def test_words_and_meaning_belong_together():
    names = {"people": ["Ann", "Bo", "Cy", "Di"], "things": ["P", "Q", "R", "S"]}
    every = [*puzzles.true_of((1, 2), "testimony"), *puzzles.true_of((0, 1, 2, 3), "table")]
    assert len({puzzles.say(one, names) for one in every}) == len(every)
