"""Decides what gets written when. One page at a time, because a local model cannot do more.

Pages a reader is waiting for are written first, in the background, so that no request has
to stay open for minutes. In quiet moments the desk writes the pages they may open next,
and drops that work the moment somebody asks for something else.
"""
import logging
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future, TimeoutError
from contextlib import contextmanager
from dataclasses import dataclass, field

from engines.weaver.engine import Weaver
from services.llm import Cancelled, ModelProblem, cancel, let_go

FORGET_AFTER = 60  # seconds a finished job waits for its reader
log = logging.getLogger("uvicorn.error")


@dataclass
class Job:
    result: Future = field(default_factory=Future)
    started: bool = False
    stop: threading.Event = field(default_factory=threading.Event)
    finished_at: float | None = None


@dataclass
class Guess:
    universe: dict
    address: str
    source: str | None

    @property
    def key(self) -> tuple[str, str]:
        return self.universe["id"], self.address


class Desk:
    def __init__(self, weaver: Weaver, patience: float, ahead: int = 0, delay: float = 2):
        self.weaver = weaver
        self.patience = patience
        self.ahead = ahead
        self.delay = delay
        self.jobs: dict[tuple, Job] = {}
        self.state = threading.Condition()  # guards everything below
        self.pen = threading.Lock()  # held while a page is being written
        self.waiting = 0  # readers' pages not finished yet
        self.quiet_since = time.monotonic()
        self.guesses: list[Guess] = []
        self.guess: Guess | None = None  # being written now
        self.stop_guess = threading.Event()
        self.held = False  # no writing ahead for now
        self.closed = False
        self.scribe: threading.Thread | None = None
        self.write_ahead(ahead)

    def write_ahead(self, pages: int) -> None:
        """How many pages to write before anybody asks for them. 0 is none."""
        with self.state:
            self.ahead = pages
            if not pages:
                self.guesses = []
                self.stop_guess.set()
            elif not self.scribe:
                self.scribe = threading.Thread(target=self._write_ahead, daemon=True)
                self.scribe.start()

    def close(self) -> None:
        with self.state:
            self.closed = True
            self.stop_guess.set()
            self.state.notify_all()

    def hold(self, held: bool) -> None:
        """Pauses writing ahead, dropping the page being written, or resumes it."""
        with self.state:
            if held and not self.held and self.guess:
                self.stop_guess.set()
            self.held = held
            self.state.notify_all()

    def while_idle(self, act: Callable, after: float = 0) -> bool:
        """Does something no page may be written during, if none has been for `after` seconds."""
        if self.waiting or time.monotonic() - self.quiet_since < after or not self.pen.acquire(blocking=False):
            return False
        try:
            act()
            return True
        finally:
            self.pen.release()

    @contextmanager
    def turn(self):
        """The use of the model, for other work somebody is waiting for."""
        with self.state:
            self.waiting += 1
            self.stop_guess.set()
        try:
            with self.pen:
                yield
        finally:
            with self.state:
                self.waiting -= 1
                self.quiet_since = time.monotonic()
                self.state.notify_all()

    # Pages somebody is waiting for

    def visit(self, universe: dict, address: str, source: str | None) -> tuple[dict, bool] | dict:
        """The page and whether it is new, or the progress so far if it is not ready within `patience`."""
        key = universe["id"], address
        ready = self.weaver.archive.page(*key) or self.weaver.archive.draft(*key)
        write = lambda: self.weaver.visit(universe, address, source)  # noqa: E731
        return self._result(key, write, at_once=bool(ready))

    def rewrite(self, universe: dict, address: str, from_edition: int) -> dict:
        """The new edition, or {"stage": ...} while it is being written."""
        return self._result((universe["id"], address, from_edition),
                            lambda: self.weaver.rewrite(universe, address, from_edition))

    def reach(self, universe: dict, query: str, work: Callable) -> dict:
        """The answer of `work`, which needs the model, or {"stage": ...} while it is at it. No address starts with a question mark."""
        return self._result((universe["id"], "?" + query.lower()), work)

    def meet(self, universe: dict, who: str, work: Callable) -> dict:
        """The answer of `work`, or {"stage": ...} while it is at it. No address starts with an at sign."""
        return self._result((universe["id"], "@" + who.lower()), work)

    def imagine(self, universe: dict, work: Callable) -> dict:
        """The answer of `work`, or {"stage": ...} while it is at it. No address starts with a tilde."""
        return self._result((universe["id"], "~"), work)

    def tell(self, number: int, work: Callable) -> dict:
        """The answer of `work`, or {"stage": ...} while it is at it. It concerns no universe."""
        return self._result(("", f"mystery {number}"), work)

    def _result(self, key: tuple, write: Callable, at_once: bool = False):
        with self.state:
            job = self.jobs.get(key)
            if job and job.finished_at and time.monotonic() - job.finished_at > FORGET_AFTER:
                job = self.jobs.pop(key) and None
            if job is None and not at_once:
                job = self.jobs[key] = Job()
                self.waiting += 1
                if self.guess and self.guess.key != key[:2]:
                    self.stop_guess.set()
                # A daemon, so that stopping NEXUS does not wait for the page.
                threading.Thread(target=self._write, args=(job, write), daemon=True).start()
        if job is None:
            return write()
        try:
            return job.result.result(self.patience)
        except TimeoutError:
            if job.result.done():
                raise
            guessed = self.guess and self.guess.key == key[:2]
            return self.weaver.model.progress if job.started or guessed else {"stage": "waiting", "characters": 0}
        finally:
            if job.result.done():
                with self.state:
                    if self.jobs.get(key) is job:
                        del self.jobs[key]

    def abandon(self, universe_id: str, what: str) -> bool:
        """Nobody wants this any more. If it is being written, that ends with the next word."""
        with self.state:
            keys = [key for key, job in self.jobs.items() if key[:2] == (universe_id, what) and not job.finished_at]
            for key in keys:
                self.jobs.pop(key).stop.set()
            return bool(keys)

    def _write(self, job: Job, write: Callable) -> None:
        with self.pen:
            job.started, token = True, let_go.set(job.stop)
            try:
                if job.stop.is_set():
                    raise Cancelled
                outcome, error = write(), None
            except BaseException as problem:
                outcome, error = None, problem
            finally:
                let_go.reset(token)
        job.finished_at = time.monotonic()
        with self.state:
            self.waiting -= 1
            self.quiet_since = time.monotonic()
            self.state.notify_all()
        if error:
            job.result.set_exception(error)
        else:
            job.result.set_result(outcome)

    # Pages somebody may want next

    def look_ahead(self, universe: dict, page: dict) -> None:
        """Replaces the guesses with links of the page now being read. The menu comes last."""
        if not self.ahead:
            return
        archive = self.weaver.archive
        menu = {address for _, address in (page["site_theme"] or {}).get("nav", [])} | {page["address"].partition("/")[0]}
        links = sorted(archive.links_from(page["id"]), key=menu.__contains__)
        with self.state:
            self.guesses = [Guess(universe, address, page["address"])
                            for address in archive.unwritten(universe["id"], links)[:self.ahead]]
            self.quiet_since = time.monotonic()
            self.state.notify_all()

    def expect(self, universe: dict, address: str, source: str | None) -> None:
        """A strong hint, such as a pointer resting on a link: this page goes first."""
        if not self.ahead or not self.weaver.archive.unwritten(universe["id"], [address]):
            return
        hint = Guess(universe, address, source)
        with self.state:
            if self.guess and self.guess.key == hint.key:
                return
            self.guesses = [hint, *(guess for guess in self.guesses if guess.key != hint.key)][:self.ahead + 1]
            if self.guess:
                self.stop_guess.set()
            self.state.notify_all()

    def _write_ahead(self) -> None:
        while True:
            with self.state:
                while not self.closed:
                    rest = self.quiet_since + self.delay - time.monotonic()
                    ready = self.guesses and not self.waiting and not self.held
                    if ready and rest <= 0:
                        break
                    self.state.wait(rest if ready else None)
                if self.closed:
                    return
                self.guess = guess = self.guesses.pop(0)
                self.stop_guess.clear()
            token = cancel.set(self.stop_guess)
            try:
                with self.pen:
                    if not self.stop_guess.is_set():
                        self.weaver.prepare(guess.universe, guess.address, guess.source)
            except Cancelled:
                log.info("stopped writing %s ahead of time", guess.address)
            except ModelProblem as problem:
                log.info("could not write %s ahead of time: %s", guess.address, problem)
                with self.state:
                    self.guesses = []  # it will not go better for the others
            except Exception:
                log.exception("writing %s ahead of time failed", guess.address)
            finally:
                cancel.reset(token)
                with self.state:
                    self.guess = None
