import pytest

from services.address import BadAddress, normalize
from services.sanitize import clean_css, clean_html, read


@pytest.mark.parametrize("raw, base, expected", [
    ("DreamBank.uni/", None, "dreambank.uni"),
    ("https://dreambank.uni/Loans/?a=1#top", None, "dreambank.uni/loans"),
    ("/about", "dreambank.uni/loans/fees", "dreambank.uni/about"),
    ("rates", "dreambank.uni/loans/fees", "dreambank.uni/loans/rates"),
    ("../rates", "dreambank.uni/loans/fees", "dreambank.uni/rates"),
    ("rates.html", "dreambank.uni", "dreambank.uni/rates.html"),
    ("insomnia.club/t/9", "dreambank.uni", "insomnia.club/t/9"),
    ("//sleepedia.uni/drowse", "dreambank.uni", "sleepedia.uni/drowse"),
    ("a.uni/two words", None, "a.uni/two-words"),
])
def test_addresses(raw, base, expected):
    assert normalize(raw, base) == expected
    assert normalize(expected) == expected


@pytest.mark.parametrize("raw", ["", "dreambank", "why are nightmares expensive", "javascript:alert(1)",
                                 "mailto:a@b.uni", "a.uni/<b>", "a.uni/" + "x" * 300])
def test_rejected_addresses(raw):
    with pytest.raises(BadAddress):
        normalize(raw)


def test_html_keeps_looks_and_loses_behaviour():
    html = clean_html(
        '<h1 class="t" onclick="x()">Hi</h1><script>evil()</script><iframe src="//x"></iframe>'
        '<img src="https://real.example/p.gif"><form action="/x"><input></form>'
        '<a href="javascript:x()">bad</a><a href="/loans">Loans</a>'
        '<svg viewBox="0 0 1 1"><path d="M0 0" fill="red"/></svg>', "dreambank.uni")
    for gone in ("onclick", "script", "evil", "iframe", "img", "form", "input"):
        assert gone not in html
    assert 'class="t"' in html and 'd="M0 0"' in html
    assert read(html)[0] == {"dreambank.uni/loans": "Loans"}


def test_css_cannot_load_or_escape():
    css = clean_css('@import "https://x.example/a.css"; a{background:URL( "https://x.example/b" )}'
                    "p{fill:url(#ink)} b{background:\\75rl(https://x.example)}</style><script>")
    assert "x.example" not in css and "</" not in css
    assert "url(#ink)" in css


def test_css_escapes_in_content_survive():
    assert clean_css('p::before{content:"\\2014 "}') == 'p::before{content:"\u2014"}'
