"""Runs a local model through Ollama. https://docs.ollama.com/api/chat"""
import json
import re
import time
from collections.abc import Iterator
from urllib.parse import urlsplit

import httpx
from pydantic import BaseModel

from services.llm import ModelProblem, Reply, Request
from services.resources import MODEL_RESERVES, read_memory
from services.settings import Settings


# How Ollama says that the model did not fit or its process died. Seen with version 0.40 on a 4 GB GPU.
CRASHED = re.compile(r"terminated|out.of.memory|failed to allocate|CUDA error|cudaMalloc|unable to allocate|more system memory|"
                     r"forcibly closed|connection (?:was )?(?:reset|refused)|unexpected(?:ly)? (?:EOF|stopped)|\bEOF\b", re.I)
TRY_AGAIN = 180  # seconds after a crash before the GPU is asked for as much as at first, and twice as long each time it fails
NOT_LATER = 1800
ON_PROCESSOR = 3100  # MB that the model takes there, and gives back when it is moved
TO_SPARE = 300  # MB that should be left once the model is loaded


def describe(shape: type[BaseModel]) -> str:
    """Ollama forces answers into the schema but never shows it to the model."""
    schema = shape.model_json_schema()

    def fields(node: dict, indent: str) -> list[str]:
        lines = []
        for name, field in node["properties"].items():
            about = field.get("description") or " or ".join(field.get("enum", [])) or field["type"]
            lines.append(f"{indent}- {name}: {about}" + _amount(field))
            item = field.get("items", {}).get("$ref")
            if item:
                lines += fields(schema["$defs"][item.rsplit("/", 1)[1]], indent + "  ")
        return lines

    return "Answer with one JSON object with these fields:\n" + "\n".join(fields(schema, ""))


def _amount(field: dict) -> str:
    least, most = field.get("minItems"), field.get("maxItems")
    return f" ({least or 0} to {most})" if most else ""


class Ollama:
    paid = False

    def __init__(self, settings: Settings):
        self.models = {"weaver": settings.weaver_model, "genesis": settings.weaver_model, "oracle": settings.weaver_model, "echo": settings.weaver_model, "chronos": settings.weaver_model, "anomaly": settings.weaver_model,
                       "canon": settings.canon_model}
        for name in self.models.values():
            if name.endswith(("-cloud", ":cloud")):
                raise RuntimeError(f"{name} runs on Ollama's servers, not on this computer. Choose a local model.")
        self.steps: tuple[dict, ...] = ()
        self.configure(None, "cpu" if settings.ollama_gpu_layers == 0 else "auto", settings.ollama_num_ctx, settings.ollama_keep_alive, settings.ollama_gpu_layers)
        self.keep_alive = self.patience
        self.silence = settings.ollama_timeout_seconds
        self.url = settings.ollama_base_url.rstrip("/")
        self.here = urlsplit(self.url).hostname in ("127.0.0.1", "localhost", "::1")
        # The read timeout is for silence between pieces, which includes loading the model.
        self.client = httpx.Client(base_url=self.url, trust_env=False,
                                   timeout=httpx.Timeout(self.silence, connect=5))

    def configure(self, model: str | None, inference: str, context: int, patience: str, layers: int = 99) -> None:
        """Takes effect with the next request. `model` is for everything, or None to leave the models as they are."""
        if model:
            self.models = dict.fromkeys(self.models, model)
        self.context = context
        self.max_output = {"weaver": context * 3 // 8, "genesis": context * 3 // 8, "oracle": context // 4, "echo": context // 8, "chronos": context // 12, "anomaly": context // 12,
                           "canon": context // 8}
        # About 4 characters per token in prose, nearer 3 in HTML.
        self.max_prompt_chars = (context - self.max_output["weaver"]) * 3
        # A crash is usually too little memory for the GPU, so each step asks less of it: all that fits by the
        # settings, what Ollama thinks best, and the processor alone, which is several times slower.
        steps = {"cpu": ({"num_gpu": 0},), "gpu": ({"num_gpu": layers}, {})}.get(inference, ({"num_gpu": layers}, {}, {"num_gpu": 0}))
        if steps != self.steps:
            self.steps, self.step, self.stepped_down, self.wait = steps, 0, 0.0, TRY_AGAIN
        self.patience = patience

    def recover(self) -> None:
        """Starts again as if nothing had ever gone wrong."""
        self.step, self.stepped_down, self.wait = 0, 0.0, TRY_AGAIN
        self.unload()

    def stream(self, request: Request) -> Iterator[str | Reply]:
        if self.step and time.monotonic() - self.stepped_down > self.wait and self._would_fit():
            self.step = 0  # whatever took the memory has given it back
            self.wait = min(self.wait * 2, NOT_LATER)
        while True:
            started = False
            try:
                for piece in self._chat(request, self.steps[self.step]):
                    started = True
                    yield piece
                if self.step == 0:
                    self.wait = TRY_AGAIN
                return
            except _RunnerCrashed:
                last = self.step == len(self.steps) - 1
                if not last:  # and stay there for a while, as every change makes Ollama load the model again
                    self.step, self.stepped_down = self.step + 1, time.monotonic()
                if started or last:
                    raise

    def _would_fit(self) -> bool:
        """Whether Windows could set aside what the model needs. Loading it onto the GPU takes as much of that as
        if it stayed in memory, and trying in vain costs the better part of a minute."""
        if not self.here:
            return True  # the memory of the computer it runs on cannot be seen from here
        given_back = ON_PROCESSOR if self.loaded() else 0
        return read_memory().reservable + given_back >= MODEL_RESERVES + TO_SPARE

    def _chat(self, request: Request, options: dict) -> Iterator[str | Reply]:
        model = self.models[request.purpose]
        body = {
            "model": model,
            "messages": [{"role": "system", "content": request.system},
                         {"role": "user", "content": f"{request.prompt}\n\n{describe(request.shape)}"}],
            "format": request.shape.model_json_schema(),
            "think": False,
            # Without this, Ollama quietly drops the start of a prompt that is too long.
            "truncate": False,
            "keep_alive": self.keep_alive,
            "options": {"num_ctx": self.context, "num_predict": self.max_output[request.purpose], **options},
        }
        try:
            with self.client.stream("POST", "/api/chat", json=body) as response:
                if response.is_error:
                    response.read()
                    raise self._problem(model, response.status_code, response.text)
                for line in response.iter_lines():
                    if not line:
                        continue
                    part = json.loads(line)
                    if "error" in part:
                        raise self._problem(model, 500, line)
                    if text := part["message"].get("content"):
                        yield text
                    if part.get("done"):
                        cut = part.get("done_reason") == "length"
                        yield Reply(model, part.get("prompt_eval_count", 0), part.get("eval_count", 0),
                                    problem=ModelProblem("bad_answer", "It was too long and got cut off.",
                                                         retry=True) if cut else None)
        except httpx.ReadTimeout as error:
            raise ModelProblem("timeout", f"The local model was silent for {self.silence:g} seconds.") from error
        except httpx.TransportError as error:
            raise ModelProblem("offline", f"Could not reach Ollama at {self.url}.", retry=True) from error
        except (json.JSONDecodeError, KeyError) as error:
            raise ModelProblem("model_error", f"What answered at {self.url} does not look like Ollama.") from error

    @staticmethod
    def _problem(model: str, status: int, body: str) -> ModelProblem:
        try:
            message = str(json.loads(body)["error"])
        except (ValueError, KeyError, TypeError):
            message = body[:300]
        if status == 404:
            return ModelProblem("model_missing", f"Ollama does not have {model}. Run: ollama pull {model}")
        if status == 503:
            return ModelProblem("busy", "Ollama has too many requests waiting.", retry=True)
        if CRASHED.search(message):
            return _RunnerCrashed("out_of_memory", f"Ollama could not run {model}. This is usually a lack of memory.")
        if "exceeds the available context" in message:
            return ModelProblem("model_error", f"The prompt does not fit the model: {message}. Raise OLLAMA_NUM_CTX.")
        return ModelProblem("model_error", f"Ollama error {status}: {message}", retry=status >= 500)

    def loaded(self) -> bool:
        try:
            running = self.client.get("/api/ps", timeout=2).json()["models"]
        except (httpx.HTTPError, ValueError, KeyError):
            return False
        return any(model["name"] in self.models.values() for model in running)

    def detail(self) -> dict:
        """What is going on in there: which models there are, and where the one in use is."""
        found = {"url": self.url, "version": None, "installed": [], "loaded": None, "asks_for": ["all that fits", "what Ollama thinks best", "the processor only"][-1 if self.steps[self.step] == {"num_gpu": 0} else 1 if not self.steps[self.step] else 0]}
        try:
            found["version"] = self.client.get("/api/version", timeout=2).json()["version"]
            found["installed"] = [{"name": one["name"], "bytes": one["size"]} for one in self.client.get("/api/tags", timeout=3).json()["models"]
                                  if not one["name"].endswith(("-cloud", ":cloud"))]
            running = self.client.get("/api/ps", timeout=2).json()["models"]
            if mine := next((one for one in running if one["name"] in self.models.values()), None):
                found["loaded"] = {"name": mine["name"], "bytes": mine["size"], "vram_bytes": mine["size_vram"]}
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            pass
        return found

    def pull(self, model: str, hear, stop) -> None:
        """Downloads a model. `hear` is told how far it is, and `stop` ends it. What has arrived is kept by Ollama, which goes on from there."""
        try:
            with self.client.stream("POST", "/api/pull", json={"model": model}, timeout=httpx.Timeout(120, connect=5)) as response:
                if response.is_error:
                    response.read()
                    raise ModelProblem("model_error", f"Ollama could not fetch {model}.")
                for line in response.iter_lines():
                    if stop.is_set():
                        return
                    if line:
                        part = json.loads(line)
                        if "error" in part:
                            raise ModelProblem("model_error", f"Ollama could not fetch {model}: {part['error']}")
                        hear(part.get("status", ""), part.get("completed", 0), part.get("total", 0))
        except httpx.HTTPError as error:
            raise ModelProblem("offline", "The download stopped. Is this computer connected to the internet? It goes on from where it was.") from error

    def unload(self) -> None:
        for model in set(self.models.values()):
            try:
                self.client.post("/api/generate", json={"model": model, "keep_alive": 0}, timeout=10)
            except httpx.HTTPError:
                pass  # not running, so not loaded

    def linger(self, long: bool) -> None:
        self.keep_alive = self.patience if long else "45s"

    def status(self) -> dict:
        found = {"provider": "ollama", "models": self.models}
        try:
            for model in set(self.models.values()):
                response = self.client.post("/api/show", json={"model": model}, timeout=2)
                if response.status_code == 404:
                    return {**found, "state": "model_missing"}
                response.raise_for_status()
        except httpx.HTTPError:
            return {**found, "state": "offline"}
        return {**found, "state": "ready"}


class _RunnerCrashed(ModelProblem):
    pass
