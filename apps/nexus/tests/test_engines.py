import threading
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from types import SimpleNamespace

import psycopg
import pytest
from fastapi.testclient import TestClient

from api.main import create_app
from engines.weaver.engine import Weaver
from models.drafts import Claim, Conflict, PageDraft, Verdict
from services.fake_model import FakeModel
from services.llm import ModelProblem, create_model
from services.providers.claude import cost_of
from services.settings import Settings

WORLD = "U-00001"


class Scripted:
    """Gives prepared answers in order and remembers what it was asked."""

    max_prompt_chars = None

    def __init__(self, drafts, verdicts=()):
        self.drafts, self.verdicts, self.prompts = list(drafts), list(verdicts), []

    def ask(self, purpose, system, prompt, shape):
        if shape is Verdict:
            return (self.verdicts.pop(0) if self.verdicts else Verdict(conflicts=[])), "scripted"
        self.prompts.append(prompt)
        return self.drafts.pop(0), "scripted"


def draft(*claims, html='<p>Text <a href="/loans">loans</a></p>'):
    return PageDraft(title="T", site_name="S", site_description="D", css="", html=html,
                     claims=[Claim(subject=s, attribute=a, value=v, statement=f"{s} {a} {v}") for s, a, v in claims])


def visit(archive, model, address="dreambank.uni", source=None):
    return Weaver(archive, model).visit(archive.universe(WORLD), address, source)


def rows(archive, sql):
    with archive.pool.connection() as db:
        return db.execute(sql).fetchall()


def discovered(archive):
    return {r["statement"] for r in rows(archive, "SELECT statement FROM facts WHERE page_id IS NOT NULL")}


def test_second_visit_returns_the_saved_page(archive):
    model = Scripted([draft(("Vault Nine", "founded", "2120"))])
    first, new = visit(archive, model)
    again, new_again = visit(archive, model)  # would raise if it asked for another draft
    assert (new, new_again) == (True, False)
    assert first == again
    assert discovered(archive) == {"Vault Nine founded 2120"}
    assert len(archive.history(WORLD)) == 2


def test_simultaneous_visits_write_one_page(archive):
    class Slow(FakeModel):
        calls = 0

        def ask(self, purpose, *rest):
            if purpose == "weaver":
                Slow.calls += 1
                threading.Event().wait(0.3)
            return super().ask(purpose, *rest)

    with ThreadPoolExecutor(12) as pool:  # more than the connection pool holds
        pages = list(pool.map(lambda _: visit(archive, Slow())[0]["html"], range(12)))
    assert Slow.calls == 1 and len(set(pages)) == 1


def test_conflict_is_retried_and_the_better_draft_kept(archive):
    model = Scripted([draft(("Central Dream Reserve", "Founded", "1999")), draft(("Vault Nine", "keeper", "Ada"))])
    visit(archive, model)
    assert "founded in 2101" in model.prompts[1]
    assert discovered(archive) == {"Vault Nine keeper Ada"}


def test_stubborn_conflicts_are_dropped_but_the_page_survives(archive):
    bad = draft(("Vault Nine", "opened", "2999"), ("Coffee House", "owner", "Ada"), ("Moon", "colour", "blue"))
    verdict = Verdict(conflicts=[Conflict(claim=0, reason="No coffee houses", contradicts=True),
                                 Conflict(claim=1, reason="Moons may be blue", contradicts=False)])
    page, _ = visit(archive, Scripted([bad, bad], [verdict, verdict]))
    assert page["html"]
    assert discovered(archive) == {"Moon colour blue"}
    event = rows(archive, "SELECT payload FROM events WHERE type = 'page.discovered'")[0]
    assert len(event["payload"]["dropped_claims"]) == 2


def test_failed_save_leaves_nothing_behind(archive, monkeypatch):
    def fail(*_):
        raise RuntimeError("disk full")

    monkeypatch.setattr(archive, "_event", fail)
    with pytest.raises(RuntimeError):
        visit(archive, FakeModel(), "new-site.uni")
    for table in ("pages", "links"):
        assert not rows(archive, f"SELECT * FROM {table}")
    assert not discovered(archive)
    assert not rows(archive, "SELECT * FROM sites WHERE host = 'new-site.uni'")


def test_prompt_carries_what_other_pages_said(archive):
    visit(archive, Scripted([draft(("Vault Nine", "keeper", "Ada"))]))
    model = Scripted([draft()])
    visit(archive, model, "dreambank.uni/loans", "dreambank.uni")
    for expected in ("Vault Nine keeper Ada", '"loans"', "<previous_page>", "<site_css>", "Oxblood", "https://sleepedia.uni"):
        assert expected in model.prompts[0]


def test_events_cannot_be_rewritten(archive):
    with pytest.raises(psycopg.errors.RaiseException):
        rows(archive, "UPDATE events SET type = 'x' RETURNING id")


def test_spend_cap_stops_calls(archive):
    claude = create_model(Settings(
        _env_file=None, model_provider="anthropic", weaver_model="claude-sonnet-5-6", canon_model="claude-haiku-5-5",
        anthropic_api_key="unused", daily_spend_cap_usd=0.5), archive)
    archive.record_call("weaver", "claude-sonnet-5-6", 1, 1, Decimal("0.5"))
    with pytest.raises(ModelProblem) as problem:
        claude.ask("weaver", "", "", PageDraft)
    assert problem.value.code == "spend_cap"


def test_cost():
    usage = SimpleNamespace(input_tokens=5000, output_tokens=4000,
                            cache_creation_input_tokens=0, cache_read_input_tokens=None)
    assert cost_of("claude-sonnet-5-6", usage) == Decimal("0.05")


def test_http(archive, database_url):
    settings = Settings(_env_file=None, database_url=database_url)
    with TestClient(create_app(settings, FakeModel())) as http:
        assert http.get("/universes").json()[0]["id"] == WORLD
        body = http.post(f"/universes/{WORLD}/visit", json={"address": "Dreambank.uni/"}).json()
        assert body["address"] == "dreambank.uni" and body["discovered"]
        assert http.get(f"/universes/{WORLD}/history").json()[0]["address"] == "dreambank.uni"
        assert http.post(f"/universes/{WORLD}/visit", json={"address": "no"}).json()["code"] == "bad_address"
        assert http.get("/universes/U-99999").status_code == 404


def test_slow_page_reports_progress_and_is_written_once(archive, database_url):
    finish, calls = threading.Event(), []

    class Slow(FakeModel):
        def ask(self, purpose, *rest):
            if purpose == "weaver":
                calls.append(1)
                assert finish.wait(20)
            return super().ask(purpose, *rest)

    settings = Settings(_env_file=None, database_url=database_url, visit_wait_seconds=0.2)
    with TestClient(create_app(settings, Slow())) as http:
        def go(address):
            return http.post(f"/universes/{WORLD}/visit", json={"address": address})

        for _ in range(3):
            reply = go("dreambank.uni")
            assert reply.status_code == 202 and reply.json()["writing"]["stage"] == "weaver"
        assert go("sleepedia.uni").json()["writing"]["stage"] == "waiting"
        finish.set()
        for address in ("dreambank.uni", "sleepedia.uni"):
            while (reply := go(address)).status_code == 202:
                pass
            assert reply.json()["discovered"]
        assert len(calls) == 2 and len(archive.history(WORLD)) == 2


def test_failure_in_the_background_is_reported_then_forgotten(archive, database_url):
    class Failing(FakeModel):
        broken = True

        def ask(self, *asked):
            threading.Event().wait(0.3)
            if self.broken:
                raise ModelProblem("offline", "Could not reach Ollama.")
            return super().ask(*asked)

    model = Failing()
    settings = Settings(_env_file=None, database_url=database_url, visit_wait_seconds=0.1)
    with TestClient(create_app(settings, model)) as http:
        def settle():
            while (reply := http.post(f"/universes/{WORLD}/visit", json={"address": "a.uni"})).status_code == 202:
                pass
            return reply

        assert settle().json()["code"] == "offline"
        model.broken = False
        assert settle().status_code == 200
