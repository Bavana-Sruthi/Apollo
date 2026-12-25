"""Finds the facts that matter to a piece of text, without a model."""
import re
from math import log

STOPWORDS = set("""a an and are as at be been but by can do does for from had has have her his i if in into is it its
more most no not of off on one or our she so than that the their them they this to under up was were what when which who
will with you your about after all also any each every some there these those very only over per just out""".split())
SAME = [set(group.split()) for group in (
    "found establish creat open launch start began begin set",
    "price cost fee rate charg worth valu fetch sell trade rent yield",
    "last long length durat night went",
    "home live population resident inhabit",
    "died die death", "asleep sleep slept",
)]
_GROUP = {word: min(group) for group in SAME for word in group}


def stem(word: str) -> str:
    word = word.removesuffix("'s").replace("'", "")
    for ending in ("ation", "ing", "ies", "ed", "es", "e", "s"):
        if word.endswith(ending) and len(word) - len(ending) >= 3:
            return word[: -len(ending)] + ("y" if ending == "ies" else "")
    return word


def stems(text: str) -> set[str]:
    return {stem(word) for word in re.findall(r"[a-z][a-z']+", text.lower()) if word not in STOPWORDS}


def meanings(text: str) -> set[str]:
    """Stems, with words that mean the same made the same."""
    return {_GROUP.get(word, word) for word in stems(text)}


def relevant(statements: list[str], about: str, limit: int) -> list[str]:
    """The statements that share the rarest words with `about`, best first. May be none."""
    bags = [stems(statement) for statement in statements]
    wanted = stems(about)
    count: dict[str, int] = {}
    for bag in bags:
        for word in bag & wanted:
            count[word] = count.get(word, 0) + 1
    scored = [(sum(log(1 + len(bags) / count[word]) for word in bag & wanted) / (4 + len(bag)), -n)
              for n, bag in enumerate(bags)]
    best = sorted((pair for pair in scored if pair[0] > 0), reverse=True)[:limit]
    return [statements[-n] for _, n in best]
