"""The launcher, with real processes in a folder, on a port and with a database of its own. No model is loaded and no other process is touched."""
import importlib.util
import json
import os
import subprocess
import sys
import time

import httpx as web
import pytest

from services.settings import ROOT

FILE = ROOT / "apps" / "launcher" / "elsewhere.py"
PORT = 3400 + int(os.environ.get("TEST_SLOT") or 0) % 90


httpx = web.Client(timeout=30)  # this computer may be busy with the other tests


def load(run=None):
    if run:
        os.environ["ELSEWHERE_RUN"], os.environ["ELSEWHERE_PORT"] = str(run), str(PORT)
    spec = importlib.util.spec_from_file_location("elsewhere_launcher", FILE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


launcher = load()


def sleeper(seconds=60):
    apart = {} if os.name == "nt" else {"start_new_session": True}
    process = subprocess.Popen([sys.executable, "-c", f"import time; time.sleep({seconds})"], **apart)
    return process, {"pid": process.pid, "born": launcher.birth(process.pid)}


def test_a_process_is_known_by_its_birth():
    process, entry = sleeper()
    try:
        assert entry["born"] and launcher.ours(entry) and launcher.birth(os.getpid()) != entry["born"]
        assert not launcher.ours({**entry, "born": "1"}) and launcher.end({**entry, "born": "1"}) and process.poll() is None  # the number was given to somebody else
        assert launcher.end(entry) and process.wait(5) is not None and not launcher.ours(entry) and launcher.birth(entry["pid"]) is None
    finally:
        process.kill()
    assert not launcher.ours(None) and not launcher.ours({})


def test_it_waits_longer_each_time_something_falls(monkeypatch):
    now = [100.0]
    monkeypatch.setattr(launcher.time, "monotonic", lambda: now[0])
    child = launcher.Child("x", [], ROOT, {})
    assert [child.fell() for _ in range(7)] == [1, 2, 5, 10, 20, 60, 60]
    now[0] += launcher.WITHIN + 1
    assert child.fell() == 1


def test_the_doctor_says_what_to_do(monkeypatch):
    fine = {one["what"]: one for one in launcher.doctor()}
    assert fine["Docker"]["ok"] and fine["Ollama"]["ok"]
    monkeypatch.setattr(launcher, "find", lambda tool: None)
    ill = {one["what"]: one for one in launcher.doctor()}
    assert not ill["Docker"]["ok"] and "docs.docker.com" in ill["Docker"]["advice"] and "ollama.com" in ill["Ollama"]["advice"] and "Docker is running" not in ill
    with pytest.raises(launcher.Trouble, match="Ollama is not installed"):
        launcher.prepare()


def test_a_taken_port_is_explained(monkeypatch):
    monkeypatch.setattr(launcher, "interface", lambda: None)
    monkeypatch.setattr(launcher, "taken", lambda port: True)
    with pytest.raises(launcher.Trouble, match="in use by another program"):
        launcher.prepare()


def run(*words, env):
    return subprocess.run([sys.executable, str(FILE), *words], env=env, capture_output=True, text=True, encoding="utf-8", timeout=120)


def until(true, seconds=40):
    end = time.monotonic() + seconds
    while not (found := true()):
        assert time.monotonic() < end, "it did not happen"
        time.sleep(0.2)
    return found


@pytest.fixture
def running(archive, database_url, tmp_path):
    """ELSEWHERE as somebody would start it, with a stand-in for the model."""
    url = "postgresql://{user}:{password}@{host}:{port}/{dbname}".format(**__import__("psycopg").conninfo.conninfo_to_dict(database_url))
    env = {**os.environ, "ELSEWHERE_RUN": str(tmp_path / "run"), "ELSEWHERE_PORT": str(PORT), "DATABASE_URL": url, "NEXUS_FAKE_MODEL": "1", "BACKUPS": str(tmp_path / "shelf")}
    env.pop("ALSO_KNOWN_AS", None)
    begun = run("start", "--no-window", env=env)
    try:
        assert begun.returncode == 0, begun.stdout + begun.stderr
        yield env, tmp_path / "run"
    finally:
        done = run("stop", "--keep-archive", env=env)
        assert done.returncode == 0, done.stdout


def test_from_start_to_stop(running):
    env, folder = running
    at = f"http://localhost:{PORT}"
    said = lambda: json.loads((folder / "launcher.json").read_text(encoding="utf-8"))  # noqa: E731
    state = said()
    children = {child["name"]: child for child in state["children"]}
    assert state["said"] == "ready" and "ELSEWHERE" in httpx.get(at).text and httpx.get(f"{at}/system").json()["supervised"] and httpx.get(f"http://[::1]:{PORT}/health").is_success
    assert 11435 <= state["ollama_port"] <= 11444 and httpx.get(f"http://127.0.0.1:{state['ollama_port']}/api/version").is_success
    assert run("status", env=env).returncode == 0
    again = run("start", "--no-window", env=env)
    assert "running already" in again.stdout and said()["children"] == state["children"]
    httpx.post(f"{at}/universes/U-00001/visit", json={"address": "dreambank.uni"})
    before = httpx.get(f"{at}/universes/U-00001/history").json()

    # NEXUS and Ollama fall over, and are back without anybody doing anything.
    for name in ("nexus", "ollama"):
        assert launcher.end(children[name])
        now = until(lambda: (found := said())["said"] == "ready" and {child["name"]: child for child in found["children"]}[name]["pid"] != children[name]["pid"] and found)
        children = {child["name"]: child for child in now["children"]}
    until(lambda: launcher.answers(f"{at}/health"))
    assert httpx.get(f"{at}/universes/U-00001/history").json() == before

    # Asked to start again, from the interface.
    pid = children["nexus"]["pid"]
    assert httpx.post(f"{at}/system/do/restart").status_code == 202
    until(lambda: (found := said())["said"] == "ready" and {child["name"]: child["pid"] for child in found["children"]}["nexus"] != pid)
    assert httpx.get(f"{at}/universes/U-00001/history").json() == before and launcher.ours(state["supervisor"])


def test_an_unexpected_end_leaves_nothing_behind(running):
    """The supervisor is ended by force, as if the computer had been switched off."""
    env, folder = running
    state = json.loads((folder / "launcher.json").read_text(encoding="utf-8"))
    process = state["supervisor"]
    if os.name == "nt":
        subprocess.run(["taskkill", "/PID", str(process["pid"]), "/F"], capture_output=True)  # only itself, not its children
        until(lambda: not any(launcher.ours(child) for child in state["children"]), 10)
    else:
        os.kill(process["pid"], 9)
    begun = run("start", "--no-window", env=env)
    assert begun.returncode == 0, begun.stdout
    now = json.loads((folder / "launcher.json").read_text(encoding="utf-8"))
    assert now["supervisor"] != process and not any(launcher.ours(child) for child in state["children"])


def test_stopping_from_the_interface(running):
    env, folder = running
    state = json.loads((folder / "launcher.json").read_text(encoding="utf-8"))
    assert httpx.post(f"http://localhost:{PORT}/system/do/stop").status_code == 202
    until(lambda: not any(launcher.ours(one) for one in [state["supervisor"], *state["children"]]))
    assert run("status", env=env).returncode == 3
