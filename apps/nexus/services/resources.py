"""Keeps ELSEWHERE a good guest: the more the computer needs its memory, the less we take.

calm      normal
tight     no writing ahead, and the model leaves memory soon after it was last used
critical  the model leaves almost as soon as nobody is waiting for it

A page somebody asked for is always written. Nothing here interrupts one.
"""
import ctypes
import logging
import sys
import threading
from dataclasses import dataclass

log = logging.getLogger("uvicorn.error")

# What qwen3:4b takes when it is loaded, in MB: memory in use, and memory Windows sets aside
# for it (which it needs even for the part that lives on the GPU). Measured, see docs.
MODEL_USES, MODEL_RESERVES = 800, 3900

GRACE = 20  # idle seconds before unloading under pressure, as the next click often comes sooner


@dataclass
class Memory:
    total: int  # MB
    free: int  # MB that programs can use now
    reservable: int  # MB that programs can still set aside, including the page file


def read_memory() -> Memory:
    if sys.platform == "win32":
        class Status(ctypes.Structure):
            _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong),
                        *((name, ctypes.c_ulonglong) for name in (
                            "total", "free", "limit", "reservable", "virtual", "virtual_free", "extended"))]

        status = Status()
        status.length = ctypes.sizeof(Status)
        ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
        return Memory(*(value >> 20 for value in (status.total, status.free, status.reservable)))
    with open("/proc/meminfo", encoding="ascii") as file:
        found = {line.split(":")[0]: int(line.split()[1]) >> 10 for line in file}
    return Memory(found["MemTotal"], found["MemAvailable"], found["MemAvailable"] + found["SwapFree"])


def judge(memory: Memory, loaded: bool, before: str = "calm", tight_mb: int = 0) -> str:
    """How much room there is, or would be if the model were loaded.

    Counting the model either way keeps this from going round in circles: loading it, finding
    memory short, unloading it, finding memory plentiful, and loading it again."""
    tight = tight_mb or min(max(memory.total // 10, 1000), 3000)
    free = memory.free - (0 if loaded else MODEL_USES)
    reservable = memory.reservable - (0 if loaded else MODEL_RESERVES)
    room = min(free, reservable)
    # Windows can often grow its page file, so little left to reserve is less urgent.
    if free < tight // 2 or reservable < tight // 4:
        return "critical"
    if room < tight or (before != "calm" and room < tight * 5 // 4):  # some way back before relaxing
        return "tight"
    return "calm"


class Keeper:
    """Watches memory and tells the desk and the model how to behave."""

    def __init__(self, desk, model, tight_mb: int = 0, every: float = 5, read=None, grace: float = GRACE):
        self.desk, self.model, self.tight_mb, self.every, self.grace = desk, model, tight_mb, every, grace
        self.read = read or read_memory
        self.level = "calm"
        self.memory = self.read()
        self.loaded = False
        self._stop = threading.Event()

    def start(self) -> None:
        # Not before anything else can happen: an Ollama that has only just been started takes seconds to answer.
        threading.Thread(target=self._watch, daemon=True).start()

    def close(self) -> None:
        self._stop.set()

    def _watch(self) -> None:
        while True:
            try:
                self.look()
            except Exception:
                log.exception("could not check memory")
            if self._stop.wait(self.every):
                return

    def look(self) -> None:
        self.memory, self.loaded = self.read(), self.model.loaded()
        level = judge(self.memory, self.loaded, self.level, self.tight_mb)
        if level != self.level:
            log.warning("memory is %s: %d MB free, %d MB reservable", level, self.memory.free, self.memory.reservable)
        self.level = level
        self.model.linger(level == "calm")
        self.desk.hold(level != "calm")
        if self.loaded and level == "critical" and self.desk.while_idle(self.model.unload, self.grace):
            log.warning("unloaded the model to free memory")
            self.loaded = False

    def status(self) -> dict:
        return {"level": self.level, "free_mb": self.memory.free, "reservable_mb": self.memory.reservable,
                "model_loaded": self.loaded, "writing_ahead": self.level == "calm" and self.desk.ahead > 0}
