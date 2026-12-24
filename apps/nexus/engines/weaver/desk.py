"""Writes pages in the background, so that no request has to stay open for minutes."""
import threading
import time
from concurrent.futures import Future, TimeoutError
from dataclasses import dataclass, field

from engines.weaver.engine import Weaver

FORGET_AFTER = 60  # seconds a finished job waits for its reader


@dataclass
class Job:
    result: Future = field(default_factory=Future)
    started: bool = False
    finished_at: float | None = None


class Desk:
    def __init__(self, weaver: Weaver, patience: float):
        self.weaver = weaver
        self.patience = patience
        self.jobs: dict[tuple[str, str], Job] = {}
        self.lock = threading.Lock()
        self.pen = threading.Lock()  # one page at a time: a local model cannot do more

    def visit(self, universe: dict, address: str, source: str | None) -> tuple[dict, bool] | dict:
        """The page and whether it is new, or the progress so far if it is not ready within `patience`."""
        key = universe["id"], address
        with self.lock:
            job = self.jobs.get(key)
            if job and job.finished_at and time.monotonic() - job.finished_at > FORGET_AFTER:
                job = None
            if job is None and self.weaver.archive.page(*key):
                self.jobs.pop(key, None)
                return self.weaver.visit(universe, address, source)
            if job is None:
                job = self.jobs[key] = Job()
                # A daemon, so that stopping NEXUS does not wait for the page.
                threading.Thread(target=self._write, args=(job, universe, address, source), daemon=True).start()
        try:
            result = job.result.result(self.patience)
        except TimeoutError:
            if not job.result.done():
                return self.weaver.model.progress if job.started else {"stage": "waiting", "characters": 0}
            raise
        finally:
            if job.result.done():
                with self.lock:
                    if self.jobs.get(key) is job:
                        del self.jobs[key]
        return result

    def _write(self, job: Job, universe: dict, address: str, source: str | None) -> None:
        with self.pen:
            job.started = True
            try:
                outcome, error = self.weaver.visit(universe, address, source), None
            except BaseException as problem:
                outcome, error = None, problem
        job.finished_at = time.monotonic()
        if error:
            job.result.set_exception(error)
        else:
            job.result.set_result(outcome)
