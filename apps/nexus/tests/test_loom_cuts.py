"""The same layout in different hands."""
import pytest

from engines.genesis.identity import identity
from engines.loom.render import LAYOUTS, weave
from engines.loom.theme import CUTS, choose
from services.sanitize import clean_css
from tests.test_words import words


@pytest.mark.parametrize("layout", LAYOUTS)
def test_every_layout_can_be_cut_every_way(layout):
    look = {"layout": layout, "palette": "tea", "type": "plain", "seed": 7, "nav": []}
    plain, sheets = weave("a.uni", "A", 1, look, words()), set()
    for cut in CUTS:
        html, css = weave("a.uni", "A", 1, {**look, "cut": cut}, words())
        assert html == plain[0] and css.startswith(plain[1]) and clean_css(css) == clean_css(css).replace("url(", "") and css.count("{") == css.count("}")
        sheets.add(css)
    assert len(sheets) == len(CUTS)


def test_found_universes_vary_and_what_has_a_look_keeps_it():
    world = identity(5)
    looks = [choose(f"site{n}.abc", "Site", "news", world=world) for n in range(60)]
    assert len({look["cut"] for look in looks}) == len(CUTS) and looks == [choose(f"site{n}.abc", "Site", "news", world=world) for n in range(60)]
    assert "cut" not in choose("dreambank.uni", "Dreambank", "bank")  # the Dream Economy stays as it is
