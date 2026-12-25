"""Does the model come back to the GPU after a crash? With the real Ollama.

uv run python -m benchmarks.recovery PID [small] [soon]     PID: the Ollama at OLLAMA_BASE_URL, which has to be one you started yourself

First its model process is ended three times while it answers, which is what a crash looks like, until NEXUS
has gone down to the processor. Then it waits as long as NEXUS does. No
memory is taken from other programs, and no other Ollama is touched. If memory is short, that shows as well.
`small` halves the context, for when there is not quite enough to load the model as usual. `soon` waits 45 seconds
instead of three minutes: how long it waits is a comparison of two times, which a test covers, and what is to be
seen here is whether the model really gets back.
If it is not on the GPU to begin with, there is nothing to come back to, and it stops.
"""
import json
import subprocess
import sys
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel, Field

from benchmarks.canon import NoArchive
from services.llm import LanguageModel, ModelProblem
from services.providers import ollama as provider
from services.resources import read_memory
from services.settings import Settings


class Tale(BaseModel):
    tale: str = Field(max_length=900, description="A dull story about a kettle, at least 120 words")


def shell(script: str) -> str:
    return subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True, text=True).stdout.strip()


def main() -> None:
    settings, mine = Settings(), int(sys.argv[1])
    if "small" in sys.argv:
        settings = settings.model_copy(update={"ollama_num_ctx": 2048})
        provider.MODEL_RESERVES -= 300  # measured: what the other half of the context takes
    if "soon" in sys.argv:
        provider.TRY_AGAIN = 45
    port = urlsplit(settings.ollama_base_url).port
    if port == 11434 or shell(f"(Get-NetTCPConnection -State Listen -LocalPort {port}).OwningProcess") != str(mine):
        raise SystemExit("That is not the Ollama that NEXUS would ask, or it may be somebody else's.")
    log: list[dict] = []

    def where() -> str:
        models = httpx.get(f"{settings.ollama_base_url}/api/ps", timeout=5).json()["models"]
        return "nowhere" if not models else f"{100 * models[0]['size_vram'] // models[0]['size']}% on the GPU"

    def ask(ollama, what: str, crash: bool = False) -> None:
        model, said, started = LanguageModel(ollama, NoArchive(), 1, 0), "", time.monotonic()
        if crash:
            def end() -> None:
                while model.progress["characters"] < 40 and time.monotonic() - started < 60:
                    time.sleep(0.05)
                shell(f"Get-CimInstance Win32_Process -Filter \"ParentProcessId={mine} and Name='llama-server.exe'\" | % {{ Stop-Process -Id $_.ProcessId -Force }}")
            threading.Thread(target=end, daemon=True).start()
        try:
            model.ask("canon", "You tell dull stories.", "Tell one.", Tale)
        except ModelProblem as problem:
            said = f"{problem.code}: {problem}"
        log.append({"what": what, "seconds": round(time.monotonic() - started, 1), "problem": said, "next_time": ollama.steps[ollama.step], "model_is": where(),
                    "reservable_mb": read_memory().reservable})
        print(log[-1], flush=True)

    raw = provider.Ollama._problem

    def heard(model, status, body):
        print("   Ollama says:", body[:260].replace("\\n", " "), flush=True)
        return raw(model, status, body)

    provider.Ollama._problem = staticmethod(heard)
    ollama = provider.Ollama(settings)
    ask(ollama, "as usual")
    if ollama.step or log[0]["model_is"].startswith("0%") or log[0]["model_is"] == "nowhere":
        raise SystemExit("It does not fit on the GPU now, so this would show nothing. Close something large first.")
    ask(ollama, "its process ends while it answers", crash=True)
    ask(ollama, "and again", crash=True)
    ask(ollama, "a third time", crash=True)
    ask(ollama, "straight afterwards")
    ask(ollama, "still before it is time")
    print(f"waiting {provider.TRY_AGAIN} s", flush=True)
    time.sleep(max(0, ollama.wait - (time.monotonic() - ollama.stepped_down)) + 2)
    ask(ollama, "when it is time to try again")
    ask(ollama, "and from then on")
    (Path(__file__).parent / "results" / ("recovery-small.json" if "small" in sys.argv else "recovery.json")).write_text(json.dumps(log, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
