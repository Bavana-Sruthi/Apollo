"""The Ollama provider over real HTTP, against a stand-in server. The `live` test uses the real one."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from engines.weaver import prompts
from models.drafts import PageDraft, Verdict
from services.llm import LanguageModel, ModelProblem, create_model
from services.providers import ollama as ollama_provider
from services.providers.ollama import describe
from services.resources import Memory
from services.settings import Settings

GOOD = '{"conflicts": []}'
CRASH = (500, {"error": "llama-server process has terminated: CUDA error"})


def said(text, reason="stop"):
    """An answer the way Ollama streams it: a few characters per line, then the totals."""
    pieces = [{"message": {"content": text[n:n + 7]}, "done": False} for n in range(0, len(text), 7)]
    return 200, *pieces, {"message": {"content": ""}, "done": True, "done_reason": reason,
                          "prompt_eval_count": 11, "eval_count": 5}


@pytest.fixture
def ollama():
    """Replies with `answers` in order and keeps the bodies it was sent."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self):
            body = json.loads(self.rfile.read(int(self.headers["content-length"])))
            if self.path == "/api/show":
                status, *lines = 200, {}
            else:
                server.asked.append(body)
                status, *lines = server.answers.pop(0)
            self.send_response(status)
            self.end_headers()
            for line in lines:
                self.wfile.write(json.dumps(line).encode() + b"\n")
                self.wfile.flush()

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    server.answers, server.asked = [], []
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield server
    server.shutdown()
    server.server_close()


def local(archive, server=None, **options) -> LanguageModel:
    port = server.server_port if server else 9  # nothing listens on 9
    options = {"ollama_base_url": f"http://127.0.0.1:{port}", **options}
    model = create_model(Settings(_env_file=None, **options), archive)
    model.pause = 0
    return model


def ask(model):
    return model.ask("canon", "the laws", "the page", Verdict)


def test_local_is_the_default_and_free(archive, ollama):
    ollama.answers = [said(GOOD)]
    model = local(archive, ollama, daily_spend_cap_usd=0)  # a cap of nothing does not stop it
    assert ask(model) == (Verdict(conflicts=[]), "qwen3:4b")
    assert archive.spent_today() == 0
    with archive.pool.connection() as db:
        call = db.execute("SELECT * FROM model_calls").fetchone()
    assert (call["input_tokens"], call["output_tokens"]) == (11, 5)


def test_request_is_structured_and_never_truncated(archive, ollama):
    ollama.answers = [said(GOOD)]
    ask(local(archive, ollama, canon_model="other:1b", ollama_num_ctx=16384))
    sent = ollama.asked[0]
    assert sent["model"] == "other:1b" and sent["options"]["num_ctx"] == 16384
    assert sent["format"] == Verdict.model_json_schema()
    assert sent["truncate"] is False
    assert "which law or fact it contradicts" in sent["messages"][1]["content"]  # a field description


def test_fields_are_described_to_the_model():
    text = describe(PageDraft)
    assert "- html: Contents of <body>" in text and "  - attribute: A property" in text


@pytest.mark.parametrize("bad", [said("not json"), said('{"wrong": 1}'), said('{"conflicts": [', "length")])
def test_unusable_answer_is_asked_for_again(archive, ollama, bad):
    ollama.answers = [bad, said(GOOD)]
    ask(local(archive, ollama))
    assert "previous answer" in ollama.asked[1]["messages"][1]["content"]


def test_gives_up_after_the_set_number_of_attempts(archive, ollama):
    ollama.answers = [said("no")] * 4
    with pytest.raises(ModelProblem, match="malformed"):
        ask(local(archive, ollama, model_attempts=3))
    assert len(ollama.asked) == 3


@pytest.mark.parametrize("broken", [
    (503, {"error": "server busy"}),
    (200, {"message": {"content": '{"conf'}, "done": False}, {"error": "runner failed"}),
    (200, {"message": {"content": GOOD}, "done": False}),  # ends without saying it is done
])
def test_passing_failures_are_retried(archive, ollama, broken):
    ollama.answers = [broken, said(GOOD)]
    assert ask(local(archive, ollama))[0] == Verdict(conflicts=[])


def test_gpu_crash_falls_back_to_the_processor(archive, ollama):
    ollama.answers = [CRASH, CRASH, said(GOOD)]
    ask(local(archive, ollama))
    assert [body["options"].get("num_gpu") for body in ollama.asked] == [99, None, 0]


@pytest.mark.parametrize("message", [
    "llama-server reported out-of-memory during startup: cudaMalloc failed: out of memory\nggml_backend_buft_alloc_buffer_n_default: failed to allocate CUDA0 buffer",
    "an error was encountered while running the model: CUDA error\nCUDA error: an illegal memory access was encountered",
    "llama-server process has terminated: exit status 0xc0000409", "model requires more system memory (5.1 GiB) than is available (2.0 GiB)",
])
def test_what_ollama_really_says_when_it_does_not_fit(archive, ollama, message):
    ollama.answers = [(500, {"error": message}), said(GOOD)]
    ask(local(archive, ollama))
    assert [body["options"].get("num_gpu") for body in ollama.asked] == [99, None]


def test_the_gpu_is_tried_again_after_a_while(archive, ollama, monkeypatch):
    now, room = [1000.0], [9000]
    monkeypatch.setattr(ollama_provider.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(ollama_provider, "read_memory", lambda: Memory(16000, 4000, room[0]))
    ollama.answers = [CRASH, CRASH, said(GOOD), said(GOOD), said(GOOD), CRASH, said(GOOD)]
    model = local(archive, ollama)
    ask(model)
    now[0] += 60
    ask(model)  # still short of memory, so nothing is loaded twice
    now[0] += ollama_provider.TRY_AGAIN
    ask(model)
    ask(model)  # and once it does not fit, one step down is enough
    assert [body["options"].get("num_gpu") for body in ollama.asked] == [99, None, 0, 0, 99, 99, None]
    # While there is no room for it, it is not even tried, however long that lasts.
    ollama.answers, ollama.asked[:] = [said(GOOD), CRASH, said(GOOD), said(GOOD), said(GOOD)], []
    now[0], room[0] = now[0] + 9999, 2000
    ask(model)
    room[0] = 9000
    ask(model)  # there seems to be, but it fails, so the next try is further off
    now[0] += ollama_provider.TRY_AGAIN + 1
    ask(model)
    now[0] += ollama_provider.TRY_AGAIN
    ask(model)
    assert [body["options"].get("num_gpu") for body in ollama.asked] == [None, 99, None, None, 99]


def test_memory_is_only_judged_where_the_model_runs(archive, ollama, monkeypatch):
    """In Docker, NEXUS sees the memory of its container and not that of the computer Ollama is on."""
    now = [1000.0]
    monkeypatch.setattr(ollama_provider.time, "monotonic", lambda: now[0])
    monkeypatch.setattr(ollama_provider, "read_memory", lambda: Memory(4000, 1000, 1000))
    ollama.answers = [CRASH, *[said(GOOD)] * 3]
    model = local(archive, ollama)
    ask(model)
    now[0] += ollama_provider.TRY_AGAIN + 1
    ask(model)
    model.provider.here = False
    ask(model)
    assert [body["options"].get("num_gpu") for body in ollama.asked] == [99, None, None, 99]


@pytest.mark.parametrize("answers, code", [
    ([CRASH, CRASH, CRASH], "out_of_memory"),
    ([(404, {"error": "model 'qwen3:4b' not found"})], "model_missing"),
    ([(400, {"error": "request (9 tokens) exceeds the available context size"})], "model_error"),
    ([(200, {"hello": "I am not Ollama"})], "model_error"),
])
def test_lasting_failures_are_explained_once(archive, ollama, answers, code):
    ollama.answers = list(answers)
    with pytest.raises(ModelProblem) as problem:
        ask(local(archive, ollama))
    assert problem.value.code == code and not ollama.answers


def test_without_ollama_saved_pages_still_open(archive, ollama, database_url):
    page = {"title": "T", "site_name": "S", "site_description": "D", "css": "", "html": "<p>Kept</p>", "claims": []}
    ollama.answers = [said(json.dumps(page)), said(GOOD)]
    path = "/universes/U-00001/visit"

    def app(port):
        return TestClient(create_app(Settings(
            _env_file=None, database_url=database_url, page_format="html", model_attempts=1,
            ollama_base_url=f"http://127.0.0.1:{port}")))

    with app(ollama.server_port) as http:
        assert http.get("/health").json()["model"]["state"] == "ready"
        assert http.post(path, json={"address": "dreambank.uni"}).json()["discovered"]
    with app(9) as http:
        health = http.get("/health")
        assert health.status_code == 200 and health.json()["model"]["state"] == "offline"
        assert http.post(path, json={"address": "dreambank.uni"}).json()["html"] == "<p>Kept</p>"
        failed = http.post(path, json={"address": "sleepedia.uni"})
        assert failed.status_code == 503 and failed.json()["code"] == "offline"


@pytest.mark.parametrize("options", [
    {"weaver_model": "big-model:480b-cloud"},  # Ollama would send this one to its servers
    {"model_provider": "anthropic"},  # still set to a local model
])
def test_wrong_kind_of_model_is_refused_at_startup(archive, options):
    with pytest.raises(RuntimeError):
        create_model(Settings(_env_file=None, **options), archive)


def test_prompt_is_cut_to_fit_but_keeps_its_task():
    page = {"address": "a.uni", "title": "A", "css": "c" * 9000, "html": "<p>" + "h" * 9000}
    around = {"site": None, "sibling": page, "inbound": [], "others": [], "pages": [page] * 40}
    facts = [{"statement": "A fact."}] * 40
    complaint = [{"claim": None, "reason": "No coffee houses"}]
    whole = prompts.request("a.uni/b", around, facts, page, complaint)
    cut = prompts.request("a.uni/b", around, facts, page, complaint, room=7000)
    assert len(whole) > 20000 and len(cut) <= 7000
    assert "<address>a.uni/b</address>" in cut and "No coffee houses" in cut


@pytest.mark.live
def test_real_ollama(archive):
    model = create_model(Settings(), archive)
    if model.status()["state"] != "ready":
        pytest.skip(f"Ollama: {model.status()}")
    verdict, name = model.ask("canon", "Report claims that contradict the laws.",
                              "Law: coffee does not exist.\nClaims:\n0. The bank is on Hesper Street.", Verdict)
    assert isinstance(verdict, Verdict) and name == model.provider.models["canon"]
