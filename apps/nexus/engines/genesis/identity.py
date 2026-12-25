"""How a whole universe looks: its colours, its habits of design, and its sigil."""
import colorsys
from math import cos, pi, sin

from engines.genesis.coordinates import dice_for

HEADINGS = ["font-variant:small-caps", "text-transform:lowercase", "text-transform:uppercase;letter-spacing:.09em",
            "font-style:italic", "font-weight:400", "letter-spacing:.03em"]
LINKS = ["underline dotted", "underline wavy 1px", "underline double", "underline", "underline dashed"]
BANDS = ["90deg,{a} 0 14px,{b} 14px 28px", "45deg,{a} 0 8px,{b} 8px 16px", "90deg,{a} 0 2px,{b} 2px 9px",
         "90deg,{a} 0 30px,{b} 30px 34px,{a} 34px 38px,{b} 38px 42px", "135deg,{a} 0 3px,{b} 3px 12px",
         "90deg,{a} 0 60px,{b} 60px 64px"]


def _hex(hue: float, light: float, strength: float) -> str:
    return "#" + "".join(f"{round(part * 255):02x}" for part in colorsys.hls_to_rgb(hue % 1, light, strength))


def _luminance(colour: str) -> float:
    parts = [int(colour[n:n + 2], 16) / 255 for n in (1, 3, 5)]
    r, g, b = (p / 12.92 if p <= 0.03928 else ((p + 0.055) / 1.055) ** 2.4 for p in parts)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def contrast(a: str, b: str) -> float:
    low, high = sorted((_luminance(a), _luminance(b)))
    return (high + 0.05) / (low + 0.05)


def _readable(hue: float, strength: float, backs: list[str], dark: bool, least: float) -> str:
    """The most colourful version of a hue that can still be read on all of `backs`."""
    steps = range(35, 100) if dark else range(60, 0, -1)
    for step in steps:
        colour = _hex(hue, step / 100, strength)
        if all(contrast(colour, back) >= least for back in backs):
            return colour
    return "#ffffff" if dark else "#000000"


def palette(hue: float, dark: bool, dice) -> tuple[str, ...]:
    """ground, ink, accent, second, panel: the same roles as in LOOM's own palettes."""
    strength = dice.uniform(0.18, 0.5)
    light = dice.uniform(0.07, 0.17) if dark else dice.uniform(0.84, 0.94)
    ground = _hex(hue, light, strength)
    panel = _hex(hue + dice.uniform(-0.03, 0.03), light + (0.05 if dark else -0.05), strength)
    other = hue + dice.choice((0.08, -0.08, 0.33, 0.5, 0.58, -0.33))
    ink = _readable(hue, 0.25, [ground, panel], dark, 9)
    accent = _readable(other, dice.uniform(0.55, 0.9), [ground, panel], dark, 4.8)
    return ground, ink, accent, _hex(other, 0.45 if dark else 0.68, 0.35), panel


def sigil(seed: int) -> str:
    """An SVG path on a 100 by 100 field, with the symmetry of a snowflake or a seal."""
    dice = dice_for(seed, "sigil")
    folds, path = dice.choice((2, 3, 4, 5, 6, 8)), []
    strokes = [[(dice.uniform(6, 46), dice.uniform(-0.5, 0.5)) for _ in range(dice.choice((2, 3, 3)))]
               for _ in range(dice.choice((2, 3)))]
    for fold in range(folds):
        for side in (1, -1):
            for stroke in strokes:
                points = [(50 + r * cos(2 * pi * fold / folds + side * a * pi / folds - pi / 2),
                           50 + r * sin(2 * pi * fold / folds + side * a * pi / folds - pi / 2)) for r, a in stroke]
                path.append("M" + "L".join(f"{x:.1f} {y:.1f}" for x, y in points))
    ring = dice.choice((0, 47, 30))
    if ring:
        path.append(f"M{50 - ring} 50a{ring} {ring} 0 1 0 {2 * ring} 0a{ring} {ring} 0 1 0 -{2 * ring} 0")
    return "".join(path)


def identity(seed: int) -> dict:
    dice = dice_for(seed, "colours")
    hue, mostly_dark = dice.random(), dice.random() < 0.4
    # One family of colours, with a stranger in it.
    hues = [hue, hue + 0.04, hue - 0.06, hue + 0.12, hue + 0.5]
    palettes = [palette(h, mostly_dark != (n in (2, 4)), dice) for n, h in enumerate(hues)]
    return {"palettes": palettes, "sigil": sigil(seed), "heading": dice.choice(HEADINGS), "links": dice.choice(LINKS),
            "band": dice.choice(BANDS), "corner": dice.choice((0, 0, 0, 3, 10, 22))}
