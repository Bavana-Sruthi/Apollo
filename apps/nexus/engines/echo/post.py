"""Carries messages between a visitor and the people of a universe, one answer at a time."""
import logging
import queue
import threading
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager

from engines.echo.engine import Echo, Nobody
from services.llm import ModelProblem

log = logging.getLogger("uvicorn.error")
PATIENCE = 5  # seconds between signs of life


class Post:
    """`turn` gives the use of the model, which pages, searches and universes also need."""

    def __init__(self, echo: Echo, turn: Callable[[], AbstractContextManager]):
        self.echo, self.turn = echo, turn
        self.busy: set[tuple[str, int]] = set()
        self.guard = threading.Lock()

    def send(self, universe: dict, person: dict, text: str, signed: str) -> Iterator[dict]:
        """Keeps the message, then yields the answer as it is written."""
        archive, key = self.echo.archive, (universe["id"], person["id"])
        with self.guard:
            if key in self.busy:
                yield {"problem": {"code": "busy", "message": f"{person['name']} is still writing."}}
                return
            self.busy.add(key)
        lines: queue.Queue = queue.Queue()
        try:
            if text:
                lines.put({"kept": archive.add_message(*key, True, text, signed)})
            # In a thread of its own, so that the answer is finished and kept if the visitor leaves.
            threading.Thread(target=self._answer, args=(universe, person, key, lines), daemon=True).start()
        except BaseException:
            self._free(key)
            raise
        while True:
            try:
                line = lines.get(timeout=PATIENCE)
            except queue.Empty:
                yield {"waiting": True}
                continue
            yield line
            if "done" in line or "problem" in line:
                return

    def _answer(self, universe: dict, person: dict, key: tuple[str, int], lines: queue.Queue) -> None:
        try:
            with self.turn():
                done = self.echo.answer(universe, person["id"], lambda piece: lines.put({"piece": piece}))
                self._free(key)  # the next message may be sent, and waits its turn like everything else
                lines.put({"done": done})
                # The model is here now and may be gone later, so this is the time to think back.
                try:
                    self.echo.settle(universe, person["id"])
                except ModelProblem as problem:
                    log.info("%s could not sum up a correspondence: %s", person["name"], problem)
        except ModelProblem as problem:
            lines.put({"problem": {"code": problem.code, "message": str(problem)}})
        except Nobody as problem:
            lines.put({"problem": {"code": "nobody", "message": str(problem)}})
        except Exception:
            log.exception("an answer from %s failed", person["name"])
            lines.put({"problem": {"code": "model_error", "message": "Something went wrong inside NEXUS. Its log says more."}})
        finally:
            self._free(key)

    def _free(self, key: tuple[str, int]) -> None:
        with self.guard:
            self.busy.discard(key)
