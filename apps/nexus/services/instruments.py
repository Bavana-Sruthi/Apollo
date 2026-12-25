"""What ELSEWHERE can say about the computer it runs on, and about itself. Looked up when asked, never in the background."""
import collections
import ctypes
import logging
import os
import platform
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

from services.resources import read_memory

STARTED = time.time()
QUIET = {"creationflags": subprocess.CREATE_NO_WINDOW} if sys.platform == "win32" else {}


class Recent(logging.Handler):
    """The last lines of the log, so that they can be shown wherever NEXUS was started from."""

    def __init__(self, lines: int = 400):
        super().__init__(logging.INFO)
        self.lines: collections.deque = collections.deque(maxlen=lines)
        self.setFormatter(logging.Formatter("%(message)s"))

    def emit(self, record: logging.LogRecord) -> None:
        text = self.format(record)
        if '"GET /system' not in text and '"GET /health' not in text and '"GET /alive' not in text:  # looking at the log is not news
            self.lines.append({"at": round(record.created), "level": record.levelname.lower(), "text": text[:2000]})


recent = Recent()


def listen() -> None:
    for name in ("uvicorn.error",):
        if recent not in (log := logging.getLogger(name)).handlers:
            log.addHandler(recent)


def own_memory() -> int | None:
    """MB that belong to this process alone."""
    if sys.platform == "win32":
        class Counters(ctypes.Structure):
            _fields_ = [("cb", ctypes.c_ulong), ("faults", ctypes.c_ulong), *((name, ctypes.c_size_t) for name in (
                "peak_set", "set", "peak_paged", "paged", "peak_nonpaged", "nonpaged", "pagefile", "peak_pagefile", "private"))]

        counters = Counters()
        counters.cb = ctypes.sizeof(Counters)
        kernel, info = ctypes.windll.kernel32, ctypes.windll.psapi.GetProcessMemoryInfo
        kernel.GetCurrentProcess.restype = info.argtypes = None
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        info.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_ulong]
        return counters.private >> 20 if info(kernel.GetCurrentProcess(), ctypes.byref(counters), counters.cb) else None
    try:
        with open("/proc/self/statm", encoding="ascii") as file:
            return int(file.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") >> 20
    except (OSError, ValueError):
        return None


class Gpu:
    """What nvidia-smi says, if there is one. It takes a moment, so an answer is good for a few seconds."""

    def __init__(self, good_for: float = 4):
        self.good_for, self.at, self.said, self.lock = good_for, 0.0, None, threading.Lock()
        self.tool = shutil.which("nvidia-smi")

    def read(self) -> dict | None:
        with self.lock:
            if not self.tool or time.monotonic() - self.at < self.good_for and self.at:
                return self.said
            try:
                out = subprocess.run([self.tool, "--query-gpu=name,memory.used,memory.total,utilization.gpu,driver_version", "--format=csv,noheader,nounits"],
                                     capture_output=True, text=True, timeout=4, **QUIET).stdout.splitlines()
                name, used, total, busy, driver = (part.strip() for part in out[0].split(","))
                self.said = {"name": name, "used_mb": int(used), "total_mb": int(total), "busy_percent": int(busy) if busy.isdigit() else None, "driver": driver}
            except (OSError, ValueError, IndexError, subprocess.SubprocessError):
                self.said = None
            self.at = time.monotonic()
            return self.said


gpu = Gpu()


def computer(folder: Path) -> dict:
    memory, disk = read_memory(), shutil.disk_usage(folder)
    return {"system": f"{platform.system()} {platform.release()}", "cores": os.cpu_count(), "memory_mb": memory.total, "free_mb": memory.free, "reservable_mb": memory.reservable,
            "disk_free_bytes": disk.free, "gpu": gpu.read()}


def advise(computer: dict) -> dict:
    """What suits a computer, by what was measured on others. See docs/hardware.md."""
    vram, memory = (computer["gpu"] or {}).get("total_mb", 0), computer["memory_mb"]
    if vram >= 3800:
        said, wanted = "The model fits on the graphics card. A new page takes about 20 seconds.", {"inference": "auto", "context": 4096, "write_ahead": 2}
    elif vram:
        said, wanted = "Part of the model fits on the graphics card. A new page takes one to two minutes.", {"inference": "auto", "context": 4096, "write_ahead": 1}
    else:
        said, wanted = "No graphics card was found that can help, so the processor does the work. A new page takes about two minutes.", {"inference": "cpu", "context": 4096, "write_ahead": 0}
    if memory < 7500:
        said, wanted = f"{said} There is little memory, so it is let go of soon after use.", {**wanted, "context": 2048, "idle_minutes": 2, "write_ahead": 0}
    return {"said": said, "settings": wanted, "enough": memory >= 7500 and computer["disk_free_bytes"] > 6 * 10**9}
