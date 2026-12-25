"""GENESIS: finds universes. It writes a founding canon and nothing else; pages are written when visited."""
import logging
import random
import threading
from contextlib import AbstractContextManager
from typing import Callable

import psycopg

from engines.genesis import survey
from engines.genesis.coordinates import dice_for, locate, seed_of
from engines.genesis.identity import identity
from models.worlds import Inspection
from services.archive import Archive
from services.llm import Cancelled, Model, ModelProblem, cancel

log = logging.getLogger("uvicorn.error")

RESERVED = {"U-00000", "U-00001"}
LEAST_FACTS = 14


class Silent(Exception):
    """There is nothing at the place asked for."""


class Genesis:
    """`turn` gives one stage at a time the use of the model, so that a reader who wants a page
    waits for a stage and not for a whole universe."""

    def __init__(self, archive: Archive, model: Model, turn: Callable[[], AbstractContextManager]):
        self.archive, self.model, self.turn = archive, model, turn
        self.stops: dict[int, threading.Event] = {}

    # Asking

    def seek(self, wish: str = "", universe_id: str | None = None) -> dict:
        """Starts looking: for a world that fits a wish, at a given place, or anywhere."""
        wish = " ".join(wish.split())
        if universe_id and (universe_id in RESERVED or self.archive.universe(universe_id)):
            raise Silent
        for _ in range(50):
            place = universe_id or f"U-{random.SystemRandom().randrange(2, 100000):05}"
            if place in RESERVED or self.archive.universe(place):
                continue
            try:
                signal = self.archive.add_signal(place, seed_of(place, wish), wish)
            except psycopg.errors.UniqueViolation:
                if universe_id:  # somebody is already looking there
                    return self.archive.signal_at(universe_id)
                continue
            self._begin(signal)
            return signal
        raise Silent

    def resume(self) -> None:
        """Goes on with whatever NEXUS was looking for when it stopped."""
        for signal in self.archive.signals_seeking():
            self._begin(signal)

    def release(self, signal_id: int) -> None:
        """Lets a signal go. Nothing of it is kept."""
        self.archive.end_signal(signal_id, "released")
        if stop := self.stops.get(signal_id):
            stop.set()

    def close(self) -> None:
        for stop in list(self.stops.values()):
            stop.set()

    def view(self, signal: dict) -> dict:
        found = signal["found"]
        done = [stage for stage in survey.STAGES if stage in found]
        waiting = next((stage for stage in survey.STAGES if stage not in found), "inspection")
        return {
            "id": signal["id"], "universe_id": signal["universe_id"], "state": signal["state"], "problem": signal["problem"],
            "wish": signal["wish"], "stage": waiting, "stages": [*survey.STAGES, "inspection"], "done": done,
            "readings": survey.readings(found, signal["seed"]),
        }

    # Looking

    def _begin(self, signal: dict) -> None:
        stop = self.stops[signal["id"]] = threading.Event()
        threading.Thread(target=self._look, args=(signal, stop), daemon=True).start()

    def _look(self, signal: dict, stop: threading.Event) -> None:
        token = cancel.set(stop)
        try:
            self.find(signal, stop)
            self.archive.end_signal(signal["id"], "found")
        except Cancelled:
            log.info("stopped looking at %s", signal["universe_id"])
        except ModelProblem as problem:
            self.archive.end_signal(signal["id"], "lost", str(problem))
        except Exception:
            if not stop.is_set():
                log.exception("looking at %s failed", signal["universe_id"])
                self.archive.end_signal(signal["id"], "lost", "Something went wrong inside NEXUS. Its log says more.")
        finally:
            cancel.reset(token)
            self.stops.pop(signal["id"], None)

    def find(self, signal: dict, stop: threading.Event | None = None) -> str:
        """All stages, then inspection. The universe exists only after the last line."""
        place, found, wish = locate(signal["seed"]), dict(signal["found"]), signal["wish"]
        for stage in survey.STAGES:
            if stage not in found:
                with self.turn():
                    if stop and stop.is_set():
                        raise Cancelled
                    found[stage] = self._stage(stage, place, wish, found)
                self.archive.keep_reading(signal["id"], found)
        with self.turn():
            if stop and stop.is_set():
                raise Cancelled
            facts = self.inspect(place, found, survey.founding_facts(place, found))
            if len(found["past"]["events"]) < 2:  # only its history fell apart, so ask about that again
                found["past"] = self._stage("past", place, wish, {k: v for k, v in found.items() if k in ("ground", "order")},
                                            ["That history could not have happened under these laws."])
                facts = self.inspect(place, found, survey.founding_facts(place, found))
            if len(facts) < LEAST_FACTS or len(found["past"]["events"]) < 2:
                raise ModelProblem("bad_answer", "It did not hold together, so it was let go.")
        looks = identity(signal["seed"])
        document = survey.founding_document(place, found, wish, looks)
        sites = found["wires"]["sites"]
        self.archive.add_universe(
            {"id": signal["universe_id"], "name": found["ground"]["name"], "tagline": found["ground"]["tagline"],
             "year": place["year"], "seed": signal["seed"], "stability": place["stability"],
             "entry_address": sites[0]["host"], "genesis": document},
            [{"host": s["host"], "name": s["name"], "description": s["description"], "style_notes": f"{s['kind']}. {s['look']}"}
             for s in sites], facts, "genesis")
        return signal["universe_id"]

    def _stage(self, stage: str, place: dict, wish: str, found: dict, problems: list[str] | None = None) -> dict:
        shape, ask, check = survey.STAGES[stage]
        prompt = ask(place, wish, found)
        for _ in range(2):
            answer, _ = self.model.ask("genesis", survey.SYSTEM,
                                       prompt + (f"\n\nLast time: {' '.join(problems)}" if problems else ""), shape)
            answer = answer.model_dump()
            problems = check(answer, place, found, self.archive.universe_names())
            if not problems:
                return answer
        raise ModelProblem("bad_answer", "The signal kept breaking up. " + " ".join(problems))

    def inspect(self, place: dict, found: dict, facts: list[tuple]) -> list[tuple]:
        """The facts that agree with the laws.

        History, customs and technology are what a small model gets wrong, so it looks at those
        again, and then once more at whatever it doubted. Measured: this keeps out about 4 in 5
        contradictions, at the price of 1 in 5 good facts, which nobody will miss."""
        laws = [*found["ground"]["nature"], *found["ground"]["society"]]
        doubted = [fact for fact in facts if fact[1] == "event" or fact[0].startswith(("customs of", "technology of"))]
        asked = len(doubted)
        for look in range(2):
            dice_for(place["year"], f"look {look}").shuffle(doubted)
            doubted = [fact for at in range(0, len(doubted), 8) for fact in self._disagreeing(laws, doubted[at:at + 8])]
        if len(doubted) == asked:  # then it is the inspection that is confused
            doubted = []
        for fact in doubted:
            log.info("left out of canon: %s", fact[3])
        gone = {fact[3] for fact in doubted}
        order, past = found["order"], found["past"]
        past["events"] = [e for e in past["events"] if f"In {e['year']}: {e['event']}" not in gone]
        for key in ("customs", "technology"):
            order[key] = [line for line in order[key] if survey._sentence(line) not in gone]
        return [fact for fact in facts if fact not in doubted]

    def _disagreeing(self, laws: list[str], facts: list[tuple]) -> list[tuple]:
        answer, _ = self.model.ask("canon", survey.INSPECTOR, survey.ask_inspector(laws, [fact[3] for fact in facts]), Inspection)
        wrong = {check.n for check in answer.checks if not check.agrees}
        return [fact for n, fact in enumerate(facts) if n in wrong]
