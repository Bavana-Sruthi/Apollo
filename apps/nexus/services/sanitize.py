"""Model output is untrusted. Pages keep their markup and look, and nothing else.

The browser also renders pages in a sandboxed iframe with a strict CSP; this is
the first of those two layers, not the only one.
"""
import re
from html.parser import HTMLParser

import nh3

from services.address import BadAddress, normalize

SCHEME = "elsewhere://"

TAGS = set("""
a abbr address article aside b bdi blockquote br caption cite code col colgroup dd del
details dfn div dl dt em figcaption figure footer h1 h2 h3 h4 h5 h6 header hr i ins kbd
li main mark nav ol p pre q s samp section small span strong sub summary sup table tbody
td tfoot th thead time tr u ul var
svg g path circle ellipse line polyline polygon rect text tspan defs linearGradient
radialGradient stop pattern
""".split())

_PAINT = {
    "fill", "stroke", "stroke-width", "stroke-dasharray", "stroke-linecap", "stroke-linejoin",
    "fill-opacity", "stroke-opacity", "opacity", "transform", "x", "y", "x1", "y1", "x2", "y2",
    "cx", "cy", "r", "rx", "ry", "d", "points", "width", "height", "offset", "stop-color",
    "stop-opacity", "font-size", "font-family", "font-weight", "letter-spacing", "text-anchor",
    "dx", "dy", "gradientUnits", "gradientTransform", "patternUnits", "patternTransform",
}
_SVG = {"svg", "g", "path", "circle", "ellipse", "line", "polyline", "polygon", "rect", "text",
        "tspan", "linearGradient", "radialGradient", "stop", "pattern"}
ATTRIBUTES: dict[str, set[str]] = {
    "*": {"class", "id", "style", "title", "lang", "dir", "role", "aria-label", "aria-hidden"},
    "a": {"href"},
    "td": {"colspan", "rowspan"},
    "th": {"colspan", "rowspan", "scope"},
    "ol": {"start", "reversed"},
    "time": {"datetime"},
    "details": {"open"},
    **{tag: set(_PAINT) for tag in _SVG},
}
ATTRIBUTES["svg"] |= {"viewBox", "preserveAspectRatio"}


def _unescape(match: re.Match) -> str:
    code = int(match[1], 16)
    char = chr(code) if 32 <= code < 0x110000 and not 0xD800 <= code < 0xE000 else ""
    return "" if char in "\"'\\" else char


def clean_css(css: str) -> str:
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    # Escapes can spell out the things removed below, so resolve them first.
    css = re.sub(r"\\([0-9a-fA-F]{1,6})\s?", _unescape, css).replace("\\", "")
    css = re.sub(r"@import[^;]*;?", "", css, flags=re.I)
    css = re.sub(r"@font-face\s*\{[^}]*\}", "", css, flags=re.I)
    # Local paint references such as url(#gradient) are the only useful url().
    css = re.sub(r"url\(\s*(?!['\"]?#)[^)]*\)", "none", css, flags=re.I)
    return css.replace("</", "").replace("<!", "").strip()


def clean_html(html: str, address: str) -> str:
    def attribute(tag: str, name: str, value: str) -> str | None:
        if name == "style":
            return clean_css(value)
        if tag == "a" and name == "href":
            if value.startswith("#"):
                return value
            try:
                return SCHEME + normalize(value, base=address)
            except BadAddress:
                return None
        return value

    return nh3.clean(
        html, tags=TAGS, attributes=ATTRIBUTES, attribute_filter=attribute,
        url_schemes={"http", "https", "elsewhere"}, link_rel=None,
    ).strip()


class _Reader(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.links: dict[str, str] = {}
        self.text: list[str] = []
        self._target: str | None = None
        self._label: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href") or ""
            self._target = href.removeprefix(SCHEME) if href.startswith(SCHEME) else None
            self._label = []

    def handle_endtag(self, tag):
        if tag == "a" and self._target:
            label = " ".join("".join(self._label).split())
            self.links.setdefault(self._target, label[:200])
            self._target = None

    def handle_data(self, data):
        self.text.append(data)
        self._label.append(data)


def read(html: str) -> tuple[dict[str, str], str]:
    """Outgoing links (address -> label) and visible text of sanitized HTML."""
    reader = _Reader()
    reader.feed(html)
    return reader.links, " ".join(" ".join(reader.text).split())
