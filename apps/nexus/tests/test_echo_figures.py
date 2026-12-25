"""People do not state figures they have made up, get wrong what they are sure of, or fall into a rut."""
import pytest

from engines.canon.rules import quantities
from engines.echo.engine import AT_A_LOSS, Echo, _made_up, _opening
from tests.test_chronos import met
from tests.test_echo import Talker
from tests.test_oracle import Topics
from tests.test_words import rows

DREAMS = "U-00001"


@pytest.mark.parametrize("sentence, made_up", [
    ("The Reserve was founded in 1987.", True), ("The Reserve was founded in 2101.", False), ("I believe it was founded in 1987.", False), ("I was born in 2140.", False),
    ("Some 40,000 people drowned there.", True), ("The rate is 9 percent.", True), ("They have heard it is 9 percent.", False), ("It costs \u01113.", False), ("It rained.", False),
    ("It was founded in 2014, but I don't know by whom.", True), ("I was told it was 2014, but it was cold.", False),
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


def test_one_shared_word_does_not_excuse_a_repetition():
    from engines.echo.engine import _said_before
    before = ["i have been refilling dream vials with air since six"]
    assert _said_before(before[0], before, [], "How old must someone be to sell a dream?")
    assert not _said_before(before[0], before, [], "What do you do with those dream vials?")
    assert not _said_before("i am a clerk", ["i am a clerk"], [], "Clerk?")


def test_old_phrases_do_not_come_back_after_a_summary(archive):
    line = "The tower leans further every single winter."
    others = ["Soup is scarce.", "Rain came early.", "Nobody mends roofs.", "Geese crossed over.", "Paint peels slowly.", "Candles burn low."]
    say = talk(archive, f"{line} Good.", *others, f"{line} The cat is well.")
    for n in range(7):
        say(f"Message {n}.")
    assert rows(archive, "SELECT summarized_to FROM inhabitants")[0]["summarized_to"] >= 0 and say("Something else entirely.") == "The cat is well."


def test_somebody_who_is_asked_to_remember_may_repeat_themselves():
    from engines.echo.engine import _said_before
    before = ["you keep bees on the harbour wall"]
    assert not _said_before(before[0], before, [], "Do you remember which animals I keep?") and _said_before(before[0], before, [], "The weather has been odd.")
    assert _said_before("i m busy with my own life", ["i m busy with my own life"], [], "Do you remember my name?")  # that is not what was asked
    assert _said_before(before[0], before, [], "The tram was late again.")


def test_there_is_always_an_answer(archive):
    say = talk(archive, "The Great Insomnia lasted forty nights.", "The Great Insomnia lasted fifty nights.")
    assert say() in AT_A_LOSS
