"""Shared by the benchmarks: one Ollama call with its timings, and what the machine is using."""
import json
import subprocess
import sys
import threading
import time

import httpx

URL = "http://127.0.0.1:11434"
client = httpx.Client(base_url=URL, trust_env=False, timeout=httpx.Timeout(600, connect=5))


def memory() -> dict:
    """MB in use now. RAM is what Ollama's own processes hold, not the whole computer."""
    out = {}
    try:
        out["vram"] = int(subprocess.run(
            ["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
            capture_output=True, text=True).stdout.split()[0])
    except (OSError, IndexError):
        out["vram"] = None
    if sys.platform == "win32":
        listing = subprocess.run(["tasklist", "/fo", "csv", "/nh"], capture_output=True, text=True).stdout
        out["ram"] = sum(int("".join(c for c in line.split('","')[4] if c.isdigit())) // 1024
                         for line in listing.splitlines()
                         if line.lower().startswith(('"ollama', '"llama-server')))
    return out


class Peak:
    """Samples memory in the background and keeps the highest values."""

    def __enter__(self):
        self.peak, self._stop = memory(), threading.Event()
        self._thread = threading.Thread(target=self._watch, daemon=True)
        self._thread.start()
        return self

    def _watch(self):
        while not self._stop.wait(2):
            for key, value in memory().items():
                self.peak[key] = max(self.peak[key] or 0, value or 0)

    def __exit__(self, *_):
        self._stop.set()
        self._thread.join()


def unload() -> None:
    for model in client.get("/api/ps").json()["models"]:
        client.post("/api/generate", json={"model": model["name"], "keep_alive": 0})
    time.sleep(2)


def chat(model: str, system: str, prompt: str, schema: dict | None = None, **options) -> dict:
    started = time.perf_counter()
    body = {"model": model, "stream": False, "think": False, "truncate": False, "options": options,
            "messages": [{"role": "system", "content": system}, {"role": "user", "content": prompt}]}
    if schema:
        body["format"] = schema
    response = client.post("/api/chat", json=body)
    seconds = time.perf_counter() - started
    data = response.json()
    if response.is_error:
        return {"error": data.get("error", "?")[-160:], "seconds": seconds}
    rate = lambda count, spent: round(data.get(count, 0) / max(data.get(spent, 0) / 1e9, 1e-9), 1)
    return {"text": data["message"]["content"], "seconds": round(seconds, 1),
            "load_s": round(data.get("load_duration", 0) / 1e9, 1),
            "prompt_tokens": data.get("prompt_eval_count"), "prompt_tps": rate("prompt_eval_count", "prompt_eval_duration"),
            "output_tokens": data.get("eval_count"), "output_tps": rate("eval_count", "eval_duration"),
            "done_reason": data.get("done_reason")}


def save(name: str, data) -> None:
    from pathlib import Path
    path = Path(__file__).parent / "results" / f"{name}.json"
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8", newline="\n")
