"""How the engines talk to a language model, whichever one it is.

A provider turns one request into streamed text. Everything that should behave the
same for all of them (validation, retries, the spend cap, the record of calls)
happens here.
"""
import json
import logging
import re
import threading
import time
from collections.abc import Iterator
from contextlib import closing
from contextvars import ContextVar
from dataclasses import dataclass
from decimal import Decimal
from typing import Protocol, TypeVar

from pydantic import BaseModel, Field, ValidationError

from services.archive import Archive
from services.settings import Settings

T = TypeVar("T", bound=BaseModel)
log = logging.getLogger("uvicorn.error")


class ModelProblem(Exception):
    """A page could not be written. `code` is what the browser shows a message for."""

    def __init__(self, code: str, message: str, retry: bool = False):
        super().__init__(message)
        self.code = code
        self.retry = retry  # whether asking again could help


class Cancelled(Exception):
    """The answer is no longer wanted."""


# Set by whoever may want to interrupt the calls made in this thread.
cancel: ContextVar[threading.Event | None] = ContextVar("cancel", default=None)
# The same for what somebody has asked for, set if they let it go.
let_go: ContextVar[threading.Event | None] = ContextVar("let_go", default=None)


class Model(Protocol):
    """What the engines use."""

    # Most characters of system and prompt together, or None if it is not a concern.
    max_prompt_chars: int | None
    # What the current call is for, and how much of its answer has arrived.
    progress: dict

    def ask(self, purpose: str, system: str, prompt: str, shape: type[T]) -> tuple[T, str]:
        """Returns the parsed answer and the name of the model that gave it."""

    # Whether the last answer given by `tell` ran out of room.
    cut_off: bool

    def tell(self, purpose: str, system: str, prompt: str) -> Iterator[str]:
        """Plain text, piece by piece."""

    def status(self) -> dict:
        """Whether it can answer right now: {"state": "ready" | <problem code>, ...}"""

    def loaded(self) -> bool: ...

    def unload(self) -> None: ...

    def linger(self, long: bool) -> None: ...


@dataclass
class Request:
    purpose: str  # "weaver", "genesis", "canon", "oracle" or "echo"
    system: str
    prompt: str
    shape: type[BaseModel]


@dataclass
class Reply:
    """Ends a provider's stream. Says what the call used, even if the text is no good."""

    model: str
    input_tokens: int
    output_tokens: int
    cost: Decimal = Decimal(0)
    problem: ModelProblem | None = None


class Provider(Protocol):
    paid: bool
    max_prompt_chars: int | None

    def stream(self, request: Request) -> Iterator[str | Reply]:
        """Yields the JSON answer piece by piece, then one Reply. Raises ModelProblem."""

    def status(self) -> dict: ...


class Words(BaseModel):
    """The shape of an answer that is only text."""

    words: str = Field(max_length=1100, description="only the finished text itself")


def unwrap(pieces: Iterator[str]) -> Iterator[str]:
    """The text inside `{"words": "..."}`, while it is still arriving. Returns what `pieces` returns."""
    raw, at = "", None  # `at` is how far the text has been read
    while True:
        try:
            raw += next(pieces)
        except StopIteration as end:
            return end.value
        if at is None:
            if not (start := re.match(r'\s*\{\s*"words"\s*:\s*"', raw)):
                continue
            at = start.end()
        # Everything up to the closing quote, but not an escape that has only half arrived.
        ready = re.compile(r'(?:[^"\\]|\\u(?![dD][89abAB])[0-9a-fA-F]{4}|\\u[dD][89abAB]..\\u[0-9a-fA-F]{4}|\\[^u])*').match(raw, at)
        if ready.end() > at:
            text, at = raw[at:ready.end()], ready.end()
            yield json.loads(f'"{text}"', strict=False)


class LanguageModel:
    def __init__(self, provider: Provider, archive: Archive, attempts: int, daily_cap: Decimal, pause: float = 2):
        self.provider = provider
        self.archive = archive
        self.attempts = attempts
        self.daily_cap = daily_cap
        self.pause = pause
        self.max_prompt_chars = provider.max_prompt_chars
        self.progress = {"stage": "weaver", "characters": 0}
        self.cut_off = False

    def status(self) -> dict:
        return self.provider.status()

    def configure(self, *how) -> None:
        if hasattr(self.provider, "configure"):
            self.provider.configure(*how)
            self.max_prompt_chars = self.provider.max_prompt_chars

    # Only a model that runs on this computer has anything to load or unload.

    def loaded(self) -> bool:
        return self.provider.loaded() if hasattr(self.provider, "loaded") else False

    def unload(self) -> None:
        if hasattr(self.provider, "unload"):
            self.provider.unload()

    def linger(self, long: bool) -> None:
        """Whether to stay in memory for a while after answering, or make room soon."""
        if hasattr(self.provider, "linger"):
            self.provider.linger(long)

    def ask(self, purpose: str, system: str, prompt: str, shape: type[T]) -> tuple[T, str]:
        correction = ""
        for attempt in range(1, self.attempts + 1):
            try:
                return self._once(Request(purpose, system, prompt + correction, shape))
            except MemoryError as error:
                self.unload()
                raise ModelProblem("out_of_memory", "This computer ran out of memory.") from error
            except ModelProblem as problem:
                log.warning("%s attempt %d/%d: %s", purpose, attempt, self.attempts, problem)
                if not problem.retry or attempt == self.attempts:
                    raise
                if problem.code == "bad_answer":
                    correction = f"\n\nYour previous answer could not be used. {problem} Answer again, correctly."
                else:
                    time.sleep(self.pause)
        raise AssertionError("unreachable: attempts is at least 1")

    def tell(self, purpose: str, system: str, prompt: str) -> Iterator[str]:
        """The answer has a shape even so: left free, a small model writes down what it is thinking. Not asked again if it fails, as part of it may have been read already."""
        self.cut_off = False
        try:
            reply = yield from unwrap(self._pieces(Request(purpose, system, prompt, Words)))
        except MemoryError as error:
            self.unload()
            raise ModelProblem("out_of_memory", "This computer ran out of memory.") from error
        if reply.problem:
            if reply.problem.code != "bad_answer":
                raise reply.problem
            self.cut_off = True

    def _pieces(self, request: Request) -> Iterator[str]:
        """Yields the text and returns the Reply."""
        if self.provider.paid and self.archive.spent_today() >= self.daily_cap:
            raise ModelProblem("spend_cap", f"Today's ${self.daily_cap} spend cap is used up. It resets at 00:00 UTC.")
        reply, stops, started = None, [stop for stop in (cancel.get(), let_go.get()) if stop], time.monotonic()
        self.progress = {"stage": request.purpose, "characters": 0}
        with closing(self.provider.stream(request)) as pieces:  # closing it stops the model
            for piece in pieces:
                if any(stop.is_set() for stop in stops):
                    raise Cancelled
                if isinstance(piece, Reply):
                    reply = piece
                else:
                    self.progress["characters"] += len(piece)
                    yield piece
        if reply is None:
            raise ModelProblem("model_error", "The model stopped before it finished.", retry=True)
        self.archive.record_call(
            request.purpose, reply.model, reply.input_tokens, reply.output_tokens, reply.cost,
            time.monotonic() - started)
        return reply

    def _once(self, request: Request) -> tuple[BaseModel, str]:
        text, pieces = [], self._pieces(request)
        while True:
            try:
                text.append(next(pieces))
            except StopIteration as end:
                reply = end.value
                break
        if reply.problem:
            raise reply.problem
        try:
            return request.shape.model_validate_json("".join(text)), reply.model
        except ValidationError as error:
            wrong = "; ".join(f"{'.'.join(map(str, e['loc'])) or 'answer'}: {e['msg']}" for e in error.errors()[:3])
            raise ModelProblem("bad_answer", f"The model's answer was malformed ({wrong}).", retry=True) from error


def create_model(settings: Settings, archive: Archive) -> LanguageModel:
    # Imported here so that a provider's own dependencies stay optional.
    if settings.model_provider == "ollama":
        from services.providers.ollama import Ollama as Chosen
    else:
        try:
            from services.providers.claude import Claude as Chosen
        except ModuleNotFoundError as error:
            raise RuntimeError("MODEL_PROVIDER=anthropic needs `uv sync --extra anthropic`") from error
    return LanguageModel(Chosen(settings), archive, settings.model_attempts,
                         Decimal(str(settings.daily_spend_cap_usd)))
