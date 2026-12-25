"""Backups, restoration, and universes that travel. Everything here happens in throwaway databases."""
import copy
import hashlib
import json
import zipfile

import psycopg
import pytest
from fastapi.testclient import TestClient
from psycopg.conninfo import make_conninfo

from api.main import create_app
from engines.genesis.identity import identity
from engines.loom import theme as themes
from services import safekeeping
from services.archive import Archive
from services.fake_model import FakeModel
from services.safekeeping import ORDER, Conflict, Parcel, Shelf, Unusable
from services.settings import Settings
from tests.test_anomaly import SEED, settle
from tests.test_genesis import discover
from tests.test_words import rows

DREAMS = "U-00001"


def fingerprint(archive, only: str | None = None) -> dict:
    """A hash of every table, or of what belongs to one universe."""
    return {table: hashlib.sha256("\n".join(
        json.dumps(row["r"], sort_keys=True) for row in rows(archive, f"SELECT to_jsonb(t) r FROM {table} t ORDER BY {order}")
        if only is None or only in (row["r"].get("universe_id"), row["r"].get("id"))).encode()).hexdigest() for table, order in ORDER.items()}


@pytest.fixture
def lived(archive, database_url, tmp_path):
    """An archive in which something of everything has happened, over HTTP."""
    settings = Settings(_env_file=None, database_url=database_url, prefetch_pages=0, multiverse_seed=SEED, backups=tmp_path / "shelf")
    place = discover(archive, "a quiet country")["id"]
    settle(archive, 4)
    with TestClient(create_app(settings, FakeModel())) as client:
        for at in (place, DREAMS):
            entry = client.get(f"/universes/{at}").json()["entry_address"]
            client.post(f"/universes/{at}/visit", json={"address": entry})
            client.post(f"/universes/{at}/editions", json={"address": entry, "edition": 1})
            person = client.post(f"/universes/{at}/inhabitants", json={"address": entry}).json()
            client.post(f"/universes/{at}/inhabitants/{person['id']}/messages", json={"text": "My name is Ilse. I keep bees.", "signed": "Ilse"})
            client.post(f"/universes/{at}/search", json={"query": "moon ferries"})
            client.post(f"/universes/{at}/search/further", json={"query": "moon ferries"})
        client.post(f"/universes/{place}/time", json={"skip": 400})
        client.post(f"/universes/{place}/search", json={"query": "news"})
        for universe in rows(archive, "SELECT id FROM universes WHERE id <> 'U-00001'"):
            client.post(f"/universes/{universe['id']}/unseal")
        client.post(f"/universes/{client.get('/multiverse').json()['signals'][0]}/listen")
        client.post("/journal/notes", json={"text": "Söme nötes ⌘ \u2028"})
        # What a stand-in model does not leave behind.
        rows(archive, "INSERT INTO model_calls (purpose, model, input_tokens, output_tokens, cost_usd, seconds) VALUES ('weaver', 'm', 1, 2, 0.000001, 1.1) RETURNING 1")
        rows(archive, f"INSERT INTO bookmarks (universe_id, address, title) VALUES ('{place}', 'a.b', 'A') RETURNING 1")
        rows(archive, f"INSERT INTO signals (universe_id, seed, wish, state) VALUES ('U-44444', 44, 'x', 'lost') RETURNING 1")
        rows(archive, f"INSERT INTO drafts VALUES ('{place}', 'c.d', '{{\"html\": \"<p>x</p>\", \"css\": \"\"}}') RETURNING 1")
        yield client, archive, place, tmp_path


@pytest.fixture
def elsewhere(database_url):
    """A second archive, as on another computer."""
    name = f"{psycopg.conninfo.conninfo_to_dict(database_url)['dbname']}_b"
    with psycopg.connect(database_url, autocommit=True) as db:
        db.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
        db.execute(f"CREATE DATABASE {name}")
    other = Archive(make_conninfo(database_url, dbname=name))
    other.open()
    yield other
    other.close()
    with psycopg.connect(database_url, autocommit=True) as db:
        for aside in safekeeping.set_aside(other):
            db.execute(f"DROP DATABASE {aside['name']} WITH (FORCE)")
        db.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")


def test_every_table_is_accounted_for(archive):
    there = {row["tablename"] for row in rows(archive, "SELECT tablename FROM pg_tables WHERE schemaname = 'public'")}
    assert there == {*ORDER, "schema_migrations", "preferences"}
    refers = rows(archive, "SELECT conrelid::regclass::text a, confrelid::regclass::text b FROM pg_constraint WHERE contype = 'f' AND conrelid <> confrelid")
    place = {table: n for n, table in enumerate(ORDER)}
    assert all(place[one["b"]] < place[one["a"]] for one in refers)


def test_a_backup_puts_everything_back(lived, elsewhere):
    _, archive, _, folder = lived
    before = fingerprint(archive)
    assert sum(value != hashlib.sha256(b"").hexdigest() for value in before.values()) >= 26  # most tables have something in them
    rows(elsewhere, "INSERT INTO preferences VALUES ('model', '\"mine\"') RETURNING 1")
    safekeeping.back_up(archive, folder / "a.elsewhere")
    assert fingerprint(archive) == before
    done = safekeeping.restore(elsewhere, folder / "a.elsewhere")
    assert fingerprint(elsewhere) == before and done["universes"] == 6
    assert [row["name"] for row in safekeeping.set_aside(elsewhere)] == [done["set_aside"]]
    assert rows(elsewhere, "SELECT value FROM preferences")[0]["value"] == "mine"  # that is about the computer
    # Numbers go on where they were, and history is still protected.
    person = rows(elsewhere, "SELECT max(id) n FROM messages")[0]["n"]
    who = rows(elsewhere, "SELECT universe_id u, id FROM inhabitants LIMIT 1")[0]
    assert elsewhere.add_message(who["u"], who["id"], True, "Still there?", "")["id"] > person
    with pytest.raises(psycopg.errors.RaiseException):
        rows(elsewhere, "UPDATE happenings SET day = 1 RETURNING 1")
    assert safekeeping.discard(elsewhere, "postgres") is False and safekeeping.discard(elsewhere, done["set_aside"]) and not safekeeping.set_aside(elsewhere)


def test_a_universe_travels_alone(lived, elsewhere):
    _, archive, place, folder = lived
    mine = fingerprint(archive)
    dreams = fingerprint(elsewhere, DREAMS)
    parcel = folder / "one.elsewhere"
    safekeeping.export(archive, place, parcel)
    with Parcel(parcel) as opened:
        everything = "".join(json.dumps(row) for table in opened.manifest["tables"] for row in opened.rows(table) if table != "messages")
    others = {row["id"] for row in rows(archive, "SELECT id FROM universes")} - {place}
    assert not any(other in everything for other in others) and "anomaly:" not in everything
    assert safekeeping.bring_in(elsewhere, parcel) == {"id": place, "name": archive.universe(place)["name"]}
    for table in ("universes", "happenings", "clocks"):  # nothing in these is numbered
        assert fingerprint(elsewhere, place)[table] == fingerprint(archive, place)[table]
    for sql in ("SELECT p.address, e.edition, e.html, e.css FROM editions e JOIN pages p ON p.id = e.page_id WHERE p.universe_id = '{}' ORDER BY 1, 2",
                "SELECT i.name, m.text, m.signed, m.from_visitor FROM messages m JOIN inhabitants i ON i.id = m.inhabitant_id WHERE m.universe_id = '{}' ORDER BY m.id",
                "SELECT f.subject, f.statement, p.address, a.how FROM facts f LEFT JOIN pages p ON p.id = f.page_id LEFT JOIN acquaintance a ON a.fact_id = f.id WHERE f.universe_id = '{}' ORDER BY f.id",
                "SELECT s.host, s.theme, p.address FROM sites s LEFT JOIN pages p ON p.site_id = s.id WHERE s.universe_id = '{}' ORDER BY s.id, p.id"):
        assert rows(elsewhere, sql.format(place)) == rows(archive, sql.format(place)) != []
    assert fingerprint(elsewhere, DREAMS) == dreams and fingerprint(archive) == mine
    assert rows(elsewhere, "SELECT count(*) n FROM nodes")[0]["n"] == 0  # it arrives sealed
    # Twice is once, and nothing takes the place of something else.
    after = fingerprint(elsewhere)
    with pytest.raises(Conflict, match="here already"):
        safekeeping.bring_in(elsewhere, parcel)
    assert fingerprint(elsewhere) == after
    with pytest.raises(Conflict, match="here already"):
        safekeeping.export(archive, DREAMS, folder / "d.elsewhere") and safekeeping.bring_in(elsewhere, folder / "d.elsewhere")


def test_a_place_that_is_kept_for_something_else(lived, elsewhere):
    _, archive, place, folder = lived
    safekeeping.export(archive, place, folder / "one.elsewhere")
    with pytest.raises(Conflict, match="Something else"):
        safekeeping.bring_in(elsewhere, folder / "one.elsewhere", lambda where: where == place)


def tamper(source, target, change, seal=True) -> None:
    """A copy of a parcel in which somebody has changed something, and `seal`ed it again."""
    with zipfile.ZipFile(source) as old:
        files = {name: old.read(name) for name in old.namelist()}
    manifest = json.loads(files.pop("manifest.json"))
    tables = {name: [json.loads(line) for line in data.decode().split("\n") if line] for name, data in files.items()}
    change(tables, manifest)
    with zipfile.ZipFile(target, "w", zipfile.ZIP_DEFLATED) as new:
        for name, lines in tables.items():
            data = "".join(json.dumps(line) + "\n" for line in lines).encode() if isinstance(lines, list) else lines
            new.writestr(name, data)
            table = name.removesuffix(".jsonl")
            if seal and table in manifest["tables"]:
                manifest["tables"][table].update(rows=len(lines), sha256=hashlib.sha256(data).hexdigest())
        new.writestr("manifest.json", json.dumps(manifest))


def first(tables, name):
    return tables[f"{name}.jsonl"][0]


EVIL = {
    "a pattern of its own": lambda t, m: first(t, "universes")["genesis"]["checks"]["conditions"].append({"who": "x", "since": 1, "law": "x", "cannot": "(a+)+$", "unless": "y"}),
    "a rule only authors write": lambda t, m: first(t, "universes")["genesis"]["checks"].update(impossible=[{"when": "(a+)+$", "unless": "b", "law": "c"}]),
    "a colour that is not one": lambda t, m: first(t, "universes")["genesis"]["identity"]["palettes"][0].__setitem__(0, "red;} body{background:url(http://x)"),
    "a sigil that is not one": lambda t, m: first(t, "universes")["genesis"]["identity"].update(sigil='M0"/><script>'),
    "a layout that is not one": lambda t, m: first(t, "sites").update(theme={**themes.choose("a.b", "A", "b"), "layout": "../x"}),
    "an address that is not one": lambda t, m: first(t, "pages").update(address="javascript:alert(1)"),
    "another universe": lambda t, m: first(t, "facts").update(universe_id=DREAMS),
    "two universes": lambda t, m: t["universes.jsonl"].append({**first(t, "universes"), "id": "U-54321", "seed": 5}),
    "history that did not happen": lambda t, m: first(t, "happenings").update(statement="Nothing happened."),
    "a state that does not follow": lambda t, m: first(t, "clocks")["state"]["levels"].update(trust=999),
    "facts that never were": lambda t, m: first(t, "acquaintance").update(fact_id=10**9),
    "a mystery": lambda t, m: (t.update({"mysteries.jsonl": []}), m["tables"].update(mysteries={"rows": 0, "sha256": "", "columns": ["number"]})),
    "a table that is not one": lambda t, m: (t.update({"pg_shadow.jsonl": []}), m["tables"].update(pg_shadow={"rows": 0, "sha256": "", "columns": ["x"]})),
    "a column that is not one": lambda t, m: (first(t, "clocks").update(x=1), m["tables"]["clocks"]["columns"].append("x")),
    "a file beside them": lambda t, m: t.update({"../evil.py": b"x"}),
    "a later version": lambda t, m: m.update(version=99),
    "another kind": lambda t, m: m.update(kind="archive"),
}


@pytest.mark.parametrize("what", EVIL)
def test_a_changed_universe_is_not_let_in(lived_once, what):
    archive, parcel, folder = lived_once
    before = fingerprint(archive)
    tamper(parcel, folder / "evil.elsewhere", EVIL[what])
    with pytest.raises(Unusable):
        safekeeping.bring_in(archive, folder / "evil.elsewhere")
    assert fingerprint(archive) == before


@pytest.fixture(scope="module")
def parcel(database_url, tmp_path_factory):
    """One universe that has been lived in, packed once for all the tests that try to change it."""
    archive, folder = Archive(database_url), tmp_path_factory.mktemp("parcel")
    archive.open()
    with archive.pool.connection() as db:
        db.execute("TRUNCATE universes, model_calls, signals, multiverse, mysteries CASCADE")
    archive.load_handcrafted()
    place = discover(archive, "a country of lamps")["id"]
    with TestClient(create_app(Settings(_env_file=None, database_url=database_url, prefetch_pages=0), FakeModel())) as client:
        entry = client.get(f"/universes/{place}").json()["entry_address"]
        client.post(f"/universes/{place}/visit", json={"address": entry})
        person = client.post(f"/universes/{place}/inhabitants", json={"address": entry}).json()
        client.post(f"/universes/{place}/inhabitants/{person['id']}/messages", json={"text": "Good evening."})
        client.post(f"/universes/{place}/time", json={"skip": 300})
    archive.pool.open() if archive.pool.closed else None
    universe = archive.universe(place)
    if not universe["genesis"]["checks"].get("conditions"):
        raise AssertionError("this universe should have somebody dead in it")
    safekeeping.export(archive, place, folder / "one.elsewhere")
    archive.close()
    return folder / "one.elsewhere"


@pytest.fixture
def lived_once(archive, parcel, tmp_path):
    return archive, parcel, tmp_path


def test_scripts_are_washed_out_on_the_way_in(lived_once):
    archive, parcel, folder = lived_once

    def change(tables, _):
        for table in ("pages", "editions"):
            first(tables, table).update(html='<p onclick="x()">Hello</p><script>alert(1)</script><a href="javascript:x">a</a><img src="http://x/y.png">',
                                        css="@import 'http://x'; body{background:url(http://x/y)}")
    tamper(parcel, folder / "x.elsewhere", change)
    place = safekeeping.bring_in(archive, folder / "x.elsewhere")["id"]
    for row in rows(archive, f"SELECT html, css FROM pages WHERE universe_id = '{place}'"):
        assert row["html"] == "<p>Hello</p><a>a</a>" and "http" not in row["css"]


@pytest.mark.parametrize("how", ["cut", "flipped", "empty", "text", "unsealed"])
def test_a_damaged_file_is_noticed(lived_once, how):
    archive, parcel, folder = lived_once
    data, bad = bytearray(parcel.read_bytes()), folder / "bad.elsewhere"
    if how == "unsealed":
        tamper(parcel, bad, lambda t, m: first(t, "facts").update(value="other"), seal=False)
    else:
        if how == "flipped":
            with zipfile.ZipFile(parcel) as inside:
                data[inside.getinfo("facts.jsonl").header_offset + 60] ^= 0xFF
        bad.write_bytes({"cut": data[:len(data) // 2], "flipped": data, "empty": b"", "text": b"hello"}[how])
    with pytest.raises(Unusable):
        safekeeping.bring_in(archive, bad)
    assert len(archive.universes()) == 1


def test_a_failed_restoration_changes_nothing(lived_once, elsewhere):
    archive, parcel, folder = lived_once
    safekeeping.back_up(archive, folder / "a.elsewhere")
    before = fingerprint(elsewhere)
    for change in (lambda t, m: first(t, "facts").update(universe_id="U-77777"), lambda t, m: m["migrations"].append("9999_later.sql"),
                   lambda t, m: first(t, "facts").update(created_at="not a time")):
        tamper(folder / "a.elsewhere", folder / "b.elsewhere", change)
        with pytest.raises(Unusable):
            safekeeping.restore(elsewhere, folder / "b.elsewhere")
    with pytest.raises(Unusable, match="one reality"):
        safekeeping.restore(elsewhere, parcel)
    name = elsewhere.url.split("dbname=")[1].split()[0]
    assert fingerprint(elsewhere) == before and not rows(elsewhere, f"SELECT 1 FROM pg_database WHERE datname LIKE '{name}_%'")


def test_an_older_archive_is_backed_up_and_brought_up_to_date(database_url, elsewhere, tmp_path):
    """A backup of an archive from before POLARIS, restored by it."""
    old = make_conninfo(database_url, dbname=elsewhere.url.split("dbname=")[1].split()[0])
    elsewhere.close()
    with psycopg.connect(database_url, autocommit=True) as db:
        name = psycopg.conninfo.conninfo_to_dict(old)["dbname"]
        db.execute(f"DROP DATABASE {name} WITH (FORCE)")
        db.execute(f"CREATE DATABASE {name}")
    before = Archive(old)
    before.pool.open(wait=True)
    before.migrate(only=set(Archive.known_migrations()[:6]))
    before.load_handcrafted()
    facts, shelf = rows(before, "SELECT count(*) n FROM facts"), Shelf(before, tmp_path)
    assert before.behind()
    safekeeping.back_up(before, tmp_path / "old.elsewhere")
    before.close()
    called = []
    now = Archive(old)
    now.open(before_change=lambda: called.append(shelf))
    assert called and not now.behind() and rows(now, "SELECT count(*) n FROM facts") == facts
    elsewhere.pool = now.pool
    safekeeping.restore(elsewhere, tmp_path / "old.elsewhere")
    assert rows(elsewhere, "SELECT count(*) n FROM facts") == facts and not elsewhere.behind()


def test_an_archive_of_a_newer_version_is_left_alone(elsewhere):
    rows(elsewhere, "INSERT INTO schema_migrations VALUES ('9999_later.sql') RETURNING 1")
    with pytest.raises(RuntimeError, match="newer version"):
        elsewhere.migrate()


def test_the_shelf(archive, tmp_path):
    shelf = Shelf(archive, tmp_path / "shelf")
    assert shelf.list() == []
    shelf.when_due()
    assert shelf.list() == []  # nothing anybody could miss
    discover(archive, "somewhere")
    shelf.when_due()
    shelf.when_due()
    assert [one["automatic"] for one in shelf.list()] == [True]
    for n in range(7):
        (tmp_path / "shelf" / f"auto-2020010100000{n}.elsewhere").write_bytes(b"old")
    made = shelf.make()
    assert made["rows"] > 50 and len(shelf.list()) == 9
    for name in ("../conftest.py", "nothing.elsewhere", "..\\x.elsewhere", ".hidden"):
        with pytest.raises(Unusable):
            shelf.path(name)
    shelf.remove(made["name"])
    assert made["name"] not in [one["name"] for one in shelf.list()]


def test_washing_twice_changes_nothing(lived):
    """What ELSEWHERE wrote itself comes back exactly as it was."""
    _, archive, *_ = lived
    for page in rows(archive, "SELECT address, html, css FROM pages"):
        again = safekeeping._wash("pages", copy.deepcopy(page))
        assert again == page


def test_what_elsewhere_makes_itself_is_let_in():
    from tests.test_anomaly import FOUND
    assert len(FOUND) >= 10 and all(safekeeping.safe_genesis(row["genesis"]) for row in FOUND)
    assert all(safekeeping.safe_theme(themes.choose(f"{n}.b", "A", kind, world=identity(n) if n % 2 else None)) for n in range(40) for kind in ("bank", "news"))
