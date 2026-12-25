"""Small drawings made from numbers. Everything is inline SVG that needs no loading."""
from math import cos, pi, sin
from random import Random


def rosette(dice: Random, size: int = 96) -> str:
    """Banknote engraving: a few nested hypotrochoids."""
    paths = []
    for ring in range(dice.choice((2, 3))):
        lobes = dice.choice((5, 7, 8, 9, 11, 12))
        depth = dice.uniform(0.18, 0.42)
        radius = 46 - ring * 13
        points = []
        for step in range(151):
            angle = 2 * pi * step / 150
            reach = radius * (1 - depth + depth * cos(lobes * angle))
            points.append(f"{50 + reach * cos(angle + depth * sin(lobes * angle)):.1f} "
                          f"{50 + reach * sin(angle + depth * sin(lobes * angle)):.1f}")
        paths.append(f'<path d="M{"L".join(points)}Z" fill="none" stroke="currentColor" stroke-width="0.7"/>')
    return _svg(size, "".join(paths))


def moon(dice: Random, size: int = 64) -> str:
    bite = dice.choice((-34, -22, 22, 34))
    stars = "".join(f'<circle cx="{dice.randrange(6, 94)}" cy="{dice.randrange(6, 94)}" r="1.3" fill="currentColor"/>'
                    for _ in range(dice.randrange(3, 8)))
    side = 1 if bite > 0 else 0
    return _svg(size, f'<path d="M50 14A36 36 0 1 {side} 50 86A{abs(bite) + 8} 36 0 1 {1 - side} 50 14Z" '
                      f'fill="currentColor"/>{stars}')


def bottle(dice: Random, size: int = 64) -> str:
    level = dice.randrange(45, 74)
    return _svg(size, '<path d="M42 10h16v20q18 10 18 34v18q0 8-8 8H32q-8 0-8-8V64q0-24 18-34Z" fill="none" '
                      'stroke="currentColor" stroke-width="3"/>'
                      f'<path d="M27 {level}q12-6 23 0t23 0v16q0 7-7 7H34q-7 0-7-7Z" fill="currentColor" opacity="0.45"/>'
                      '<line x1="38" y1="10" x2="62" y2="10" stroke="currentColor" stroke-width="6"/>')


def eye(dice: Random, size: int = 64) -> str:
    lashes = "".join(f'<line x1="{x}" y1="{54 + (50 - abs(x - 50)) * 0.32:.0f}" x2="{x + (x - 50) * 0.18:.0f}" '
                     f'y2="{66 + (50 - abs(x - 50)) * 0.36:.0f}" stroke="currentColor" stroke-width="2.5"/>'
                     for x in range(20, 81, dice.choice((10, 12, 15))))
    return _svg(size, f'<path d="M8 46Q50 82 92 46" fill="none" stroke="currentColor" stroke-width="3.5"/>{lashes}')


def burst(dice: Random, size: int = 64) -> str:
    points = dice.randrange(9, 17)
    path = "L".join(f"{50 + r * cos(pi * n / points):.1f} {50 + r * sin(pi * n / points):.1f}"
                    for n in range(2 * points) for r in ((46 if n % 2 else 33),))
    return _svg(size, f'<path d="M{path}Z" fill="currentColor"/>')


def stamp(dice: Random, words: str, size: int = 118) -> str:
    return _svg(size, '<circle cx="50" cy="50" r="46" fill="none" stroke="currentColor" stroke-width="3"/>'
                      '<circle cx="50" cy="50" r="39" fill="none" stroke="currentColor" stroke-width="1"/>'
                      f'<text x="50" y="47" text-anchor="middle" font-size="13" font-weight="700" fill="currentColor">{words}</text>'
                      f'<text x="50" y="62" text-anchor="middle" font-size="9" fill="currentColor">'
                      f'No. {dice.randrange(1000, 99999)}</text>', "stamp")


def sigil(path: str, size: int = 64) -> str:
    return _svg(size, f'<path d="{path}" fill="none" stroke="currentColor" stroke-width="2.6" stroke-linecap="round" '
                      f'stroke-linejoin="round"/>')


def emblem(dice: Random, size: int = 64) -> str:
    return dice.choice((moon, bottle, eye, rosette, burst))(dice, size)


def _svg(size: int, inside: str, name: str = "mark") -> str:
    return (f'<svg class="{name}" viewBox="0 0 100 100" width="{size}" height="{size}" aria-hidden="true">'
            f"{inside}</svg>")
