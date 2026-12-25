"""People do not state figures they have made up, get wrong what they are sure of, or fall into a rut."""
import pytest

from engines.canon.rules import quantities
from engines.echo.engine import Echo, _made_up, _opening
from tests.test_chronos import met
from tests.test_echo import Talker
from tests.test_oracle import Topics
from tests.test_words import rows

DREAMS = "U-00001"


@pytest.mark.parametrize("sentence, made_up", [
    ("The Reserve was founded in 1987.", True), ("The Reserve was founded in 2101.", False), ("I believe it was founded in 1987.", False), ("I was born in 2140.", False),
    ("Some 40,000 people drowned there.", True), ("The rate is 9 percent.", True), ("They have heard it is 9 percent.", False), ("It costs \u01113.", False), ("It rained.", False),
])
def test_figures_need_a_ground(sentence, made_up):
    assert _made_up(sentence, quantities("The Central Dream Reserve was founded in 2101.")) is made_up


def test_openings():
    assert _opening("i handle dream transactions all day") == "i handle dream transactions" and _opening("i don t know how it is") == "" and _opening("so it goes") == ""


def talk(archive, *answers, asked="What is new?"):
    dreams, model = archive.universe(DREAMS), Talker(*answers)
    echo = Echo(archive, model, Topics())
    _, page = met(archive, dreams)
    person = echo.meet(dreams, page, None)
    rows(archive, f"INSERT INTO acquaintance SELECT universe_id, {person['id']}, id, 'sure' FROM facts WHERE statement LIKE 'The Great Insomnia lasted%' ON CONFLICT DO NOTHING RETURNING 1")

    def say(text=asked):
        archive.add_message(DREAMS, person["id"], True, text, "")
        return echo.answer(dreams, person["id"], lambda _: None)["text"]
    return say


def test_what_they_are_sure_of_is_right(archive):
    say = talk(archive, "Good evening. The Great Insomnia lasted forty nights. It was a hard time.", "It was hard. The Great Insomnia lasted eleven nights.")
    assert say() == "Good evening. It was a hard time." and "eleven nights" in say("How long was the Insomnia?")


def test_an_invented_figure_is_left_out_or_doubted(archive):
    say = talk(archive, "The tower fell in 1987. The dust has settled.", "The tower fell in 1987.", "The tower fell in 1987.")
    assert say() == "The dust has settled."
    assert say("Tell me more.") == "I may have this wrong, but the tower fell in 1987."


def test_nobody_begins_every_letter_the_same_way(archive):
    say = talk(archive, "I handle dream transactions with care. Soup is good.", "I handle dream transactions at night. Rain again.",
               "I handle dream transactions by candle. The cat left.")
    assert [say(text) for text in ("One.", "Two.", "Three.")][-1] == "The cat left."
