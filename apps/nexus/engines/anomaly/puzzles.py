"""Puzzles as logic, before they are anything else.

A puzzle is a space of possibilities, one of which is so, and a set of constraints that only leaves
one answer. `holds` and `say` are the two sides of a constraint: what it means, and the words it is told
in. Nothing here knows about universes, stories or models.
"""
from collections.abc import Callable, Hashable, Iterable
from itertools import permutations, product

from engines.chronos.world import Dice

Constraint = list  # ["kind", *arguments], so that it can be saved as JSON

NTH = ("first", "second", "third", "fourth", "fifth")
COUNTS = ("no", "one", "two", "three", "four", "five")


def shuffled(dice: Dice, items: Iterable, *about) -> list:
    return [item for _, _, item in sorted((dice.roll(1 << 40, *about, n), n, item) for n, item in enumerate(items))]


# Whose is it: everybody has one habit and one mark, and no two share either. A possibility is
# (habit of each person, mark of each person), by number.

def everybody(count: int) -> list[tuple]:
    orders = list(permutations(range(count)))
    return list(product(orders, orders))


# In what order: a possibility is the place in the row of each thing.

def orders(count: int) -> list[tuple]:
    return list(permutations(range(count)))


# Who is it, if one of them lies: a possibility is (who lies, who it is).

def testimonies(count: int) -> list[tuple]:
    return list(product(range(count), range(count)))


# Who sits where: a possibility is the seat of each at a round table, counted to the right. The first is always in seat 0,
# as turning the table changes nothing.

def tables(count: int) -> list[tuple]:
    return [(0, *rest) for rest in permutations(range(1, count))]


def across(case: tuple, one: int) -> int:
    return case.index((case[one] + len(case) // 2) % len(case))


def _tried(case: tuple, guess: list[int]) -> tuple[int, int]:
    """How many figures of a guess are right and in their place, and how many are right but somewhere else."""
    placed = sum(a == b for a, b in zip(case, guess))
    return placed, sum(min(case.count(digit), guess.count(digit)) for digit in set(guess)) - placed


# Which figures: a possibility is five digits.

def figures() -> Iterable[tuple]:
    return product(range(10), repeat=5)


def holds(constraint: Constraint, case: tuple) -> bool:
    match constraint:
        # case = (habits, marks)
        case ["has", who, what, one]:
            return case[what][who] == one
        case ["lacks", who, what, one]:
            return case[what][who] != one
        case ["same", habit, mark]:
            return case[0].index(habit) == case[1].index(mark)
        case ["other", habit, mark]:
            return case[0].index(habit) != case[1].index(mark)
        # case = places in the row
        case ["before", a, b]:
            return case[a] < case[b]
        case ["next", a, b]:
            return case[a] + 1 == case[b]
        case ["apart", a, b]:
            return abs(case[a] - case[b]) == 2
        case ["not at", a, place]:
            return case[a] != place
        # case = (who lies, who it is). Whoever lies says nothing true, and the others nothing else
        case ["says is", who, one]:
            return (case[1] == one) != (case[0] == who)
        case ["says not", who, one]:
            return (case[1] != one) != (case[0] == who)
        case ["says lies", who, one]:
            return (case[0] == one) != (case[0] == who)
        case ["says honest", who, one]:
            return (case[0] != one) != (case[0] == who)
        # case = seats
        case ["right of", a, b]:
            return (case[b] + 1) % len(case) == case[a]
        case ["beside", a, b]:
            return (case[a] - case[b]) % len(case) in (1, len(case) - 1)
        case ["not beside", a, b]:
            return (case[a] - case[b]) % len(case) not in (1, len(case) - 1)
        case ["across", a, b]:
            return (case[a] - case[b]) % len(case) == len(case) // 2
        case ["not across", a, b]:
            return (case[a] - case[b]) % len(case) != len(case) // 2
        # case = digits
        case ["tried", *guess, placed, elsewhere]:
            return _tried(case, guess) == (placed, elsewhere)
        case ["sum", total]:
            return sum(case) == total
        case ["pair", i, j, total]:
            return case[i] + case[j] == total
        case ["more", i, j, by]:
            return case[i] - case[j] == by
        case ["larger", i, j]:
            return case[i] > case[j]
        case ["equal", i, j]:
            return case[i] == case[j]
        case ["odd", i, odd]:
            return case[i] % 2 == odd
        case ["contains", digit]:
            return digit in case
        case ["without", digit]:
            return digit not in case
        case ["different"]:
            return len(set(case)) == 5
        case ["double", i, j]:
            return case[i] == 2 * case[j] and case[j] > 0
    raise ValueError(f"unknown constraint {constraint}")


def say(constraint: Constraint, names: dict) -> str:
    """The constraint in words that can only be read one way."""
    people, traits, things = names.get("people", []), names.get("traits", ([], [])), names.get("things", [])
    match constraint:
        case ["has", who, what, one]:
            return f"{people[who]} {traits[what][one]}."
        case ["lacks", who, what, one]:
            return f"{people[who]} is not the one who {traits[what][one]}."
        case ["same", habit, mark]:
            return f"Whoever {traits[0][habit]} also {traits[1][mark]}."
        case ["other", habit, mark]:
            return f"Whoever {traits[0][habit]} is not the one who {traits[1][mark]}."
        case ["before", a, b]:
            return f"{things[a]} had it at some time before {things[b]} did."
        case ["next", a, b]:
            return f"It went straight from {things[a]} to {things[b]}."
        case ["apart", a, b]:
            return f"Between {things[a]} and {things[b]}, whichever had it first, there was exactly one other."
        case ["not at", a, place]:
            return f"{things[a]} was not the {NTH[place]} to have it."
        case ["says is", who, one]:
            return f"{people[who]} says that it is {people[one]}." if who != one else f"{people[who]} says: it is me."
        case ["says not", who, one]:
            return f"{people[who]} says that it is not {people[one]}." if who != one else f"{people[who]} says: it is not me."
        case ["says lies", who, one]:
            return f"{people[who]} says that {people[one]} is the one who lies."
        case ["says honest", who, one]:
            return f"{people[who]} says that {people[one]} does not lie."
        case ["right of", a, b]:
            return f"{things[a]} sits directly to the right of {things[b]}."
        case ["beside", a, b]:
            return f"{things[a]} and {things[b]} sit side by side."
        case ["not beside", a, b]:
            return f"{things[a]} and {things[b]} do not sit side by side."
        case ["across", a, b]:
            return f"{things[a]} and {things[b]} sit straight across from each other."
        case ["not across", a, b]:
            return f"{things[a]} and {things[b]} do not sit straight across from each other."
        case ["tried", *guess, placed, elsewhere]:
            return (f"Somebody has tried {' '.join(map(str, guess))}. {_how_many(placed)} right and in {'its' if placed == 1 else 'their'} place, "
                    f"and {_how_many(elsewhere).lower()} right but in another place.")
        case ["sum", total]:
            return f"The five figures come to {total}."
        case ["pair", i, j, total]:
            return f"The {NTH[i]} figure and the {NTH[j]} come to {total}."
        case ["more", i, j, by]:
            return f"The {NTH[i]} figure is larger than the {NTH[j]} by {by}."
        case ["larger", i, j]:
            return f"The {NTH[i]} figure is larger than the {NTH[j]}."
        case ["equal", i, j]:
            return f"The {NTH[i]} figure and the {NTH[j]} are the same."
        case ["odd", i, odd]:
            return f"The {NTH[i]} figure is {'odd' if odd else 'even, or nothing'}."
        case ["contains", digit]:
            return f"There is a {digit} among the figures."
        case ["without", digit]:
            return f"There is no {digit} among the figures."
        case ["different"]:
            return "No figure occurs twice."
        case ["double", i, j]:
            return f"The {NTH[i]} figure is twice the {NTH[j]}, and neither is nothing."
    raise ValueError(f"unknown constraint {constraint}")


def _how_many(count: int) -> str:
    return f"{COUNTS[count].capitalize() if count else 'None'} {'was' if count == 1 else 'were'}"


def attempts(dice: Dice, about: str, case: tuple, count: int = 40) -> list[Constraint]:
    """What came of trying some figures. Each attempt has something right about it, or nobody would remember it."""
    out = []
    for n in range(count * 3):
        guess = [case[i] if dice.roll(100, about, n, "keep", i) < 30 else dice.roll(10, about, n, "figure", i) for i in range(5)]
        placed, elsewhere = _tried(case, guess)
        if 0 < placed + elsewhere < 5 and placed < 4:
            out.append(["tried", *guess, placed, elsewhere])
    return out[:count]


def true_of(case: tuple, kind: str) -> list[Constraint]:
    """Everything worth saying about how things are."""
    if kind == "whose":
        count = range(len(case[0]))
        return [c for c in [*(["has", p, w, t] for p in count for w in (0, 1) for t in count), *(["lacks", p, w, t] for p in count for w in (0, 1) for t in count),
                            *(["same", h, m] for h in count for m in count), *(["other", h, m] for h in count for m in count)] if holds(c, case)]
    if kind == "testimony":
        count = range(max(4, *(one + 1 for one in case)))
        return [c for c in [*([k, a, b] for k in ("says is", "says not") for a in count for b in count),
                            *([k, a, b] for k in ("says lies", "says honest") for a in count for b in count if a != b)] if holds(c, case)]
    if kind == "table":
        count = range(len(case))
        return [c for c in [*(["right of", a, b] for a in count for b in count if a != b),
                            *([k, a, b] for k in ("beside", "not beside", "across", "not across") for a in count for b in count if a < b)] if holds(c, case)]
    if kind == "order":
        count = range(len(case))
        return [c for c in [*([k, a, b] for k in ("before", "next") for a in count for b in count if a != b),
                            *(["apart", a, b] for a in count for b in count if a < b), *(["not at", a, p] for a in count for p in count)] if holds(c, case)]
    five = range(5)
    pairs = [(i, j) for i in five for j in five if i != j]
    return [c for c in [["sum", sum(case)], ["different"], *(["pair", i, j, case[i] + case[j]] for i, j in pairs if i < j),
                        *(["more", i, j, case[i] - case[j]] for i, j in pairs if case[i] - case[j] > 0), *(["larger", i, j] for i, j in pairs),
                        *(["equal", i, j] for i, j in pairs if i < j), *(["double", i, j] for i, j in pairs), *(["odd", i, case[i] % 2] for i in five),
                        *(["contains", d] for d in range(10)), *(["without", d] for d in range(10))] if holds(c, case)]


def left(space: Iterable[tuple] | None, constraints: list[Constraint]) -> list[tuple]:
    """The possibilities that remain. No space means five figures, of which there are too many to go through
    if anything is said about their sum."""
    if space is None:
        total = next((one[1] for one in constraints if one[0] == "sum"), None)
        space = figures() if total is None else (
            (*four, total - sum(four)) for four in product(range(10), repeat=4) if 0 <= total - sum(four) <= 9)
    for constraint in constraints:
        space = [case for case in space if holds(constraint, case)]
    return list(space)


def answers(space: Iterable[tuple] | None, constraints: list[Constraint], ask: Callable[[tuple], Hashable]) -> set:
    return {ask(case) for case in left(space, constraints)}


def settle(dice: Dice, about: str, space: Callable[[], Iterable[tuple] | None], case: tuple, kind: str, ask: Callable[[tuple], Hashable],
           fewest: int, most: int, given: list[Constraint] = (), avoid: Callable[[Constraint], bool] = lambda _: False,
           pool: list[Constraint] | None = None, alike: int = 2) -> list[Constraint] | None:
    """The fewest things that need to be said so that only the true answer is left. None of them can be left
    out, and none gives it away alone. `given` is known anyway. `pool` is what may be said, if not everything, and no
    more than `alike` of one kind are."""
    true, pool = ask(case), [one for one in (true_of(case, kind) if pool is None else pool) if not avoid(one)]
    for attempt in range(40):
        remaining, chosen = None, []
        order = shuffled(dice, pool, about, attempt)
        if kind == "figures":  # something that rules out nearly everything first, or this takes long
            order.sort(key=lambda one: one[0] != "sum")
        per_kind: dict[str, int] = {}
        for one in order:
            if per_kind.get(one[0], 0) >= alike:  # variety
                continue
            if remaining is None:
                after = left(space(), [*given, one])
            elif len(after := left(remaining, [one])) == len(remaining):
                continue
            remaining = after
            chosen.append(one)
            per_kind[one[0]] = per_kind.get(one[0], 0) + 1
            if {ask(rest) for rest in after} == {true}:
                break
        else:
            continue
        for one in list(chosen):
            rest = [other for other in chosen if other is not one]
            if one[0] != "sum" and rest and answers(space(), [*given, *rest], ask) == {true}:
                chosen = rest
        if fewest <= len(chosen) <= most and (kind == "figures" or all(answers(space(), [*given, one], ask) != {true} for one in chosen)):
            return chosen
    return None
