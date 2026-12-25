"""Runs a local model through Ollama. https://docs.ollama.com/api/chat"""
import json
import time
from collections.abc import Iterator

import httpx
from pydantic import BaseModel

from services.llm import ModelProblem, Reply, Request
from services.settings import Settings


TRY_AGAIN = 180  # seconds after a crash before the GPU is asked for as much as at first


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
        self.models = {"weaver": settings.weaver_model, "genesis": settings.weaver_model, "oracle": settings.weaver_model, "echo": settings.weaver_model, "chronos": settings.weaver_model,
                       "canon": settings.canon_model}
        for name in self.models.values():
            if name.endswith(("-cloud", ":cloud")):
                raise RuntimeError(f"{name} runs on Ollama's servers, not on this computer. Choose a local model.")
        self.context = settings.ollama_num_ctx
        self.max_output = {"weaver": self.context * 3 // 8, "genesis": self.context * 3 // 8, "oracle": self.context // 4, "echo": self.context // 8, "chronos": self.context // 12,
                           "canon": self.context // 8}
        # About 4 characters per token in prose, nearer 3 in HTML.
        self.max_prompt_chars = (self.context - self.max_output["weaver"]) * 3
        # A crash is usually too little memory for the GPU, so each step asks less of it: all that fits by the
        # settings, what Ollama thinks best, and the processor alone, which is several times slower.
        self.steps = ({"num_gpu": settings.ollama_gpu_layers}, {}, {"num_gpu": 0})
        self.step, self.stepped_down = 0, 0.0
        self.patience = settings.ollama_keep_alive
        self.keep_alive = self.patience
        self.silence = settings.ollama_timeout_seconds
        self.url = settings.ollama_base_url.rstrip("/")
        # The read timeout is for silence between pieces, which includes loading the model.
        self.client = httpx.Client(base_url=self.url, trust_env=False,
                                   timeout=httpx.Timeout(self.silence, connect=5))

    def stream(self, request: Request) -> Iterator[str | Reply]:
        if self.step and time.monotonic() - self.stepped_down > TRY_AGAIN:
            self.step = 0  # whatever took the memory may have given it back
        while True:
            started = False
            try:
                for piece in self._chat(request, self.steps[self.step]):
                    started = True
                    yield piece
                return
            except _RunnerCrashed:
                last = self.step == len(self.steps) - 1
                if not last:  # and stay there for a while, as every change makes Ollama load the model again
                    self.step, self.stepped_down = self.step + 1, time.monotonic()
                if started or last:
                    raise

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
        if "terminated" in message or "CUDA error" in message:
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
