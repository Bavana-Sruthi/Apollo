"""Finds statements that cannot be true while a world's laws hold, by asking the model more than once.

A small model overlooks about one contradiction in five, a different one each time. So it is asked in
two opposite ways, and once more about whatever got two different answers. See docs/benchmarks-02.md.
"""
from engines.genesis.coordinates import dice_for
from models.worlds import Breaches, Inspection
from services.llm import Model

INSPECTOR = ("You check statements about a world against its laws. A statement disagrees only if it cannot be true while "
             "the laws hold. Anything the laws do not mention agrees.")
AT_ONCE = 8


def doubt(model: Model, laws: list[str], statements: list[str], seed: int) -> set[str]:
    """The statements that two of three looks reject."""
    first = look(model, laws, statements, seed, Inspection)
    second = look(model, laws, statements, seed, Breaches)
    split = [statement for statement in statements if statement in first ^ second]
    third = look(model, laws, split, seed + 1, Inspection)
    doubted = (first & second) | third
    # If everything is wrong, it is the inspection that is confused.
    return doubted if not doubted.issuperset(statements) else set()


def look(model: Model, laws: list[str], statements: list[str], seed: int, shape: type[Inspection] | type[Breaches]) -> set[str]:
    """What is rejected in one look at every statement, in an order of its own."""
    statements, wrong = list(statements), set()
    dice_for(seed, shape.__name__).shuffle(statements)
    for at in range(0, len(statements), AT_ONCE):
        some = statements[at:at + AT_ONCE]
        answer, _ = model.ask("canon", INSPECTOR, _question(laws, some), shape)
        wrong |= {some[n] for n in answer.wrong() if 0 <= n < len(some)}
    return wrong


def _question(laws: list[str], statements: list[str]) -> str:
    listed = "\n".join(f"- {law}" for law in laws)
    numbered = "\n".join(f"{n}. {statement}" for n, statement in enumerate(statements))
    return f"<laws>\n{listed}\n</laws>\n\n<statements>\n{numbered}\n</statements>"
