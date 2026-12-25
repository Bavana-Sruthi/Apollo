"""Somebody who solves a mystery over HTTP and knows only what they have read."""
import re
from collections import Counter
from collections.abc import Callable
from html import unescape

from engines.anomaly import puzzles


def figures(read: str) -> str:
    """The place that the sentences about five figures describe, if they leave only one."""
    five = range(5)
    every = [*(["sum", n] for n in range(46)), ["different"], *(["pair", i, j, n] for i in five for j in five if i < j for n in range(19)),
             *(["more", i, j, n] for i in five for j in five for n in range(1, 10)), *([kind, i, j] for kind in ("larger", "equal", "double") for i in five for j in five),
             *(["odd", i, n] for i in five for n in (0, 1)), *([kind, n] for kind in ("contains", "without") for n in range(10))]
    counts = {"none": 0, "one": 1, "two": 2, "three": 3, "four": 4}
    tried = [["tried", *map(int, digits.split()), counts[placed.lower()], counts[elsewhere]] for digits, placed, elsewhere in re.findall(
        r"Somebody has tried ([\d ]+)\. (\w+) (?:was|were) right and in (?:its|their) place, and (\w+) (?:was|were) right but in another place\.", read)]
    possible = puzzles.left(None, [*(one for one in every if puzzles.say(one, {}) in read), *tried])
    assert len(possible) == 1, f"{len(possible)} places are possible"
    return "U-" + "".join(map(str, possible[0]))


def solve(ask: Callable, write: Callable[[str, int, str], dict], begin: str, seen: Callable[[str], None] = lambda what: None) -> tuple[int, str]:
    """Listens to `begin`, follows whatever that leads to, and returns the number of the mystery and the place it hides.
    `ask(path, body)` is a request, and `write(universe, person, text)` sends a letter and returns the answer."""
    first = ask(f"/universes/{begin}/listen", {})["heard"]
    number, read, followed = first["mystery"], first["text"], Counter()

    begun: set[int] = set()

    def take(stray: dict | None) -> str:
        return f" {stray['text']}" if stray and stray["mystery"] == number else ""

    while True:
        news = ""
        # Being sent to the same place again, later, means going there again.
        ways = Counter(re.findall(r"Listen to U-\d{5}\.|Look at \S+, U-\d{5}\.|Write to whoever answers at \S+, U-\d{5}, and mention the \w+\.|Search for the \w+ in U-\d{5}\.", read))
        for way in (ways - followed).elements():
            followed[way] += 1
            at = f"/universes/{(place := re.search(r'U-[0-9]{5}', way)[0])}"
            if way.startswith("Listen"):
                while heard := ask(f"{at}/listen", {})["heard"]:
                    news += take(heard)
                    if heard["mystery"] == number:
                        break
            elif way.startswith("Search"):
                for stray in ask(f"{at}/search", {"query": re.search(r"the (\w+) in", way)[1]})["strays"]:
                    if stray["mystery"] == number and ask("/journal/keep", {"mystery": number, "n": stray["n"]})["kept"]:
                        news += take(stray)
            else:
                host = re.search(r"at (\S+), U-", way)[1]
                page = ask(f"{at}/visit", {"address": host})["html"]
                if way.startswith("Write"):
                    person = ask(f"{at}/inhabitants", {"address": host})
                    news += take(write(place, person["id"], f"Do you know anything about a {way.rpartition(' ')[2][:-1]}?")["aside"])
                for n, text in re.findall(rf'href="anomaly:{number}\.(\d+)"[^>]*>([^<]*)<', page):
                    if ask("/journal/keep", {"mystery": number, "n": int(n)})["kept"]:
                        news += f" {unescape(text)}"
            seen(way)
        read += news
        if news:
            continue
        thread = next(one for one in ask("/journal")["threads"] if one["number"] == number)
        stage = thread["stages"][-1]
        if stage["kind"] == "figures" and stage["begun"]:
            return number, figures(" ".join(one["text"] for one in thread["found"]))
        if not stage["begun"]:
            assert stage["n"] not in begun and stage["leads"], "it led nowhere"
            begun.add(stage["n"])
            read += " " + " ".join(stage["leads"])
            continue
        ink = {option: ask("/journal/conclude", {"mystery": number, "answer": option})["ink"] for option in stage["options"]}
        assert "holds" in ink.values() and "early" not in list(ink.values())[:1], ink
        seen(f"Concluded: {next(option for option, how in ink.items() if how == 'holds')}")
