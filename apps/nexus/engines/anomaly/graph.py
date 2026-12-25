"""The multiverse as a graph: which universes touch, and how to get from one to another.

Universes join one at a time, and whatever a new one touches is settled then, from the seeds alone. So the
same universes in the same order always give the same multiverse, and nothing that is there ever moves."""
from collections import deque
from collections.abc import Iterable

from engines.chronos.world import Dice

THIN = 70  # of 100 universes, those that touch others at all
SECOND = 35  # and of those, the ones that touch two

Edge = tuple[str, str]


def edge(a: str, b: str) -> Edge:
    return (a, b) if a < b else (b, a)


def thin(seed: int, multiverse: int) -> bool:
    return Dice(multiverse).roll(100, "thin", seed) < THIN


def touches(new: dict, earlier: list[dict], multiverse: int) -> list[Edge]:
    """What a universe touches when it joins: one or two of those before it, chosen by nobody. The first
    two that can touch always do. `earlier` is in the order they joined."""
    dice = Dice(multiverse)
    others = [one for one in earlier if one["thin"]]
    if not new["thin"] or not others:
        return []
    count = 1 + (dice.roll(100, "second", new["seed"]) < SECOND)
    near = sorted(others, key=lambda one: (dice.roll(1 << 40, "near", new["seed"], one["seed"]), one["id"]))
    return [edge(new["id"], one["id"]) for one in near[:count]]


def neighbours(edges: Iterable[Edge]) -> dict[str, list[str]]:
    around: dict[str, set[str]] = {}
    for a, b in edges:
        around.setdefault(a, set()).add(b)
        around.setdefault(b, set()).add(a)
    return {node: sorted(others) for node, others in around.items()}


def route(around: dict[str, list[str]], start: str, end: str) -> list[str] | None:
    """The shortest way, or None if there is none. Of equally short ones always the same."""
    came, queue = {start: None}, deque([start])
    while queue:
        node = queue.popleft()
        if node == end:
            way = []
            while node is not None:
                way.append(node)
                node = came[node]
            return way[::-1]
        for other in around.get(node, ()):
            if other not in came:
                came[other] = node
                queue.append(other)
    return None


def clusters(around: dict[str, list[str]]) -> list[list[str]]:
    """The parts of the multiverse that hang together, largest first."""
    seen, found = set(), []
    for start in sorted(around):
        if start in seen:
            continue
        part, queue = [], deque([start])
        seen.add(start)
        while queue:
            node = queue.popleft()
            part.append(node)
            for other in around[node]:
                if other not in seen:
                    seen.add(other)
                    queue.append(other)
        found.append(sorted(part))
    return sorted(found, key=lambda part: (-len(part), part))


def in_order(needs: dict[int, list[int]]) -> list[int] | None:
    """Things in an order in which each comes after what it needs, or None if they wait for each other."""
    waiting = {thing: len(set(what)) for thing, what in needs.items()}
    if any(one not in needs for what in needs.values() for one in what):
        return None
    ready, order = deque(sorted(thing for thing, count in waiting.items() if not count)), []
    while ready:
        thing = ready.popleft()
        order.append(thing)
        for other in sorted(needs):
            if thing in needs[other]:
                waiting[other] -= 1
                if not waiting[other]:
                    ready.append(other)
    return order if len(order) == len(needs) else None
