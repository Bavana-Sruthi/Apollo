"""Backups of the whole archive, and single universes that can be given away.

Both are a ZIP with a manifest and one file of rows for each table. No program but this one is needed to make or read them, and
they do not depend on the version of PostgreSQL. Nothing is ever restored over what is there: a backup is put into
a database of its own, checked, and only then takes the place of the other, which is set aside and not deleted.

Whatever comes in is treated as if a stranger had made it, because one may have.
"""
import hashlib
import json
import logging
import os
import re
import threading
import time
import zipfile
import zlib
from collections.abc import Callable, Iterator
from datetime import datetime, timezone
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.conninfo import conninfo_to_dict, make_conninfo
from psycopg.rows import dict_row

from services.address import BadAddress, normalize
from services.archive import Archive
from services.sanitize import clean_css, clean_html

log = logging.getLogger("uvicorn.error")

FORMAT, VERSION = "elsewhere", 1
APP = "0.1.0-alpha"
# Each after everything it refers to, with the order its rows go in.
ORDER = {
    "universes": "id", "sites": "id", "pages": "id", "links": "page_id, target_address", "editions": "page_id, edition", "happenings": "universe_id, seq",
    "facts": "id", "visits": "id", "events": "id", "drafts": "universe_id, address", "signals": "id", "model_calls": "id", "findings": "id", "searches": "id",
    "reaches": "universe_id, query", "inhabitants": "id", "ties": "inhabitant_id, name", "acquaintance": "inhabitant_id, fact_id", "messages": "id", "memories": "id",
    "clocks": "universe_id", "witnessed": "inhabitant_id, seq", "bookmarks": "universe_id, address", "multiverse": "only_one", "mysteries": "number",
    "nodes": "joined", "connections": "id", "clues": "mystery, n", "conclusions": "mystery, stage",
}
# `preferences` are about a computer and not about an archive, so they are in neither.
# What is left behind when a universe goes elsewhere: work in progress, and all that concerns other universes.
OF_HERE = {"drafts", "signals", "model_calls", "multiverse", "mysteries", "nodes", "connections", "clues", "conclusions"}
OF_UNIVERSE = [table for table in ORDER if table not in OF_HERE]
BY_PAGE = {"links", "editions"}
# Numbers that have to be given out again, and where they are used.
NUMBERED = ("sites", "pages", "facts", "visits", "events", "findings", "searches", "inhabitants", "messages", "memories")
POINTS = {"site_id": "sites", "page_id": "pages", "inhabitant_id": "inhabitants", "fact_id": "facts", "summarized_to": "messages"}

ROW, BATCH = 16 << 20, 200
LARGEST = {"archive": 8 << 30, "universe": 512 << 20}  # unpacked
NAME = re.compile(r"[\w.-]{1,120}\.elsewhere")
COLOUR = re.compile(r"#[0-9a-f]{6}")
SIGIL = re.compile(r"[MLa-z0-9 .\-]{1,20000}")


class Unusable(Exception):
    """A file that cannot be used, and why."""


class Conflict(Unusable):
    """What is in the file cannot be here as well."""


def stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")


# Writing

def _columns(db: psycopg.Connection, table: str) -> list[str]:
    """Those that hold something. Others are worked out by the database."""
    return [row["column_name"] for row in db.execute(
        """SELECT column_name FROM information_schema.columns WHERE table_schema = 'public' AND table_name = %s AND is_generated = 'NEVER'
           ORDER BY ordinal_position""", (table,))]


def _pack(archive: Archive, to: Path, kind: str, tables: list[str], where: Callable[[str], tuple[str, tuple]], more: dict) -> dict:
    """Everything as it was at one moment, even if somebody goes on reading and writing."""
    to.parent.mkdir(parents=True, exist_ok=True)
    draft = to.with_name(f".{to.name}.{os.getpid()}.part")
    manifest = {"format": FORMAT, "version": VERSION, "kind": kind, "made_by": APP, "made_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **more, "tables": {}}
    try:
        with psycopg.connect(archive.url, row_factory=dict_row) as db, zipfile.ZipFile(draft, "w", zipfile.ZIP_DEFLATED, compresslevel=5) as out:
            db.execute("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
            there = {row["tablename"] for row in db.execute("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")}
            manifest["migrations"] = [row["name"] for row in db.execute("SELECT name FROM schema_migrations ORDER BY name")]
            for table in tables:
                if table not in there:  # a backup of an archive that has not been brought up to date yet
                    continue
                columns, (condition, values), rows, seal = _columns(db, table), where(table), 0, hashlib.sha256()
                with db.cursor(name=f"pack_{table}") as cursor, out.open(f"{table}.jsonl", "w") as file:
                    cursor.itersize = BATCH
                    listed = sql.SQL(", ").join(map(sql.Identifier, columns))
                    cursor.execute(sql.SQL("SELECT to_jsonb(r)::text AS line FROM (SELECT {} FROM {} t WHERE {} ORDER BY {}) r").format(
                        listed, sql.Identifier(table), sql.SQL(condition), sql.SQL(ORDER[table])), values)
                    for row in cursor:
                        line = (row["line"] + "\n").encode()
                        file.write(line)
                        seal.update(line)
                        rows += 1
                manifest["tables"][table] = {"rows": rows, "sha256": seal.hexdigest(), "columns": columns}
            out.writestr("manifest.json", json.dumps(manifest, indent=1))
        with open(draft, "rb+") as file:
            os.fsync(file.fileno())
        os.replace(draft, to)  # there is never half a backup under its name
    finally:
        draft.unlink(missing_ok=True)
    return manifest


def back_up(archive: Archive, to: Path) -> dict:
    return _pack(archive, to, "archive", list(ORDER), lambda _: ("true", ()), {})


def export(archive: Archive, universe_id: str, to: Path) -> dict:
    """One universe, with its pages, people, letters and past. Nothing that concerns another is in it."""
    universe = archive.universe(universe_id)
    if not universe:
        raise Unusable("There is no such reality.")

    def where(table: str) -> tuple[str, tuple]:
        if table in BY_PAGE:
            return "page_id IN (SELECT id FROM pages WHERE universe_id = %s)", (universe_id,)
        return ("id = %s" if table == "universes" else "universe_id = %s"), (universe_id,)

    return _pack(archive, to, "universe", OF_UNIVERSE, where, {"universe": {key: universe[key] for key in ("id", "name", "seed")}})


# Reading

class Parcel:
    """A file that came in. Nothing in it is believed before it has been looked at."""

    def __init__(self, path: Path, kind: str | None = None):
        try:
            self.zip = zipfile.ZipFile(path)
        except (zipfile.BadZipFile, OSError) as error:
            raise Unusable("That is not a file ELSEWHERE made, or it is damaged.") from error
        try:
            self.manifest = self._manifest(kind)
        except BaseException:
            self.zip.close()
            raise

    def __enter__(self) -> "Parcel":
        return self

    def __exit__(self, *_) -> None:
        self.zip.close()

    def _manifest(self, kind: str | None) -> dict:
        inside = {info.filename: info for info in self.zip.infolist()}
        if len(inside) != len(self.zip.infolist()) or "manifest.json" not in inside or inside["manifest.json"].file_size > 1 << 20:
            raise Unusable("That is not a file ELSEWHERE made.")
        try:
            manifest = json.loads(self.zip.read("manifest.json"))
            told, version, what = manifest["tables"], manifest["version"], manifest["kind"]
            fine = manifest["format"] == FORMAT and what in LARGEST and isinstance(version, int) and all(
                table in ORDER and isinstance(said["rows"], int) and isinstance(said["sha256"], str) and all(re.fullmatch(r"\w+", name) for name in said["columns"])
                for table, said in told.items()) and all(isinstance(name, str) for name in manifest["migrations"])
        except (ValueError, KeyError, TypeError, AttributeError, zipfile.BadZipFile) as error:
            raise Unusable("That is not a file ELSEWHERE made, or it is damaged.") from error
        if not fine:
            raise Unusable("That is not a file ELSEWHERE made, or a newer version made it.")
        if version > VERSION:
            raise Unusable("A newer version of ELSEWHERE made this file. Bring this one up to date first.")
        if kind and what != kind:
            raise Unusable("That is a backup of a whole archive, not one reality." if what == "archive" else "That is one reality, not a backup.")
        if set(inside) != {"manifest.json", *(f"{table}.jsonl" for table in told)}:
            raise Unusable("There is something in this file that does not belong there, or something is missing.")
        if sum(info.file_size for info in inside.values()) > LARGEST[what]:
            raise Unusable("That is larger than anything ELSEWHERE makes.")
        if what == "universe" and set(told) - set(OF_UNIVERSE):
            raise Unusable("There is something in this file that does not belong there.")
        return manifest

    def rows(self, table: str) -> Iterator[dict]:
        """Every row, and an error at the end if they are not the ones that were packed."""
        said, seal, count, left = self.manifest["tables"][table], hashlib.sha256(), 0, self.zip.getinfo(f"{table}.jsonl").file_size
        try:
            with self.zip.open(f"{table}.jsonl") as file:
                while line := file.readline(ROW + 1):
                    left -= len(line)
                    if len(line) > ROW or left < 0:
                        raise Unusable("There is a row in this file that is too large.")
                    seal.update(line)
                    count += 1
                    row = json.loads(line)
                    if not isinstance(row, dict) or set(row) != set(said["columns"]):
                        raise Unusable("A row in this file is not what it should be.")
                    yield row
        except (zipfile.BadZipFile, zlib.error, ValueError, OSError, EOFError, RecursionError) as error:
            raise Unusable("This file is damaged.") from error
        if count != said["rows"] or seal.hexdigest() != said["sha256"]:
            raise Unusable("This file is damaged: it does not hold what it held when it was made.")

    def check(self) -> dict:
        """Reads all of it, without using any of it."""
        for table in self.manifest["tables"]:
            for _ in self.rows(table):
                pass
        return self.manifest


# What a stranger could have put into it

def _words(value, limit: int = 4000) -> bool:
    return isinstance(value, str) and len(value) <= limit


def _habits(look: dict) -> bool:
    """These become part of a stylesheet, so only the ones there are will do."""
    from engines.genesis.identity import BANDS, HEADINGS, LINKS

    return look["heading"] in HEADINGS and look["links"] in LINKS and look["band"] in BANDS and isinstance(look["corner"], int) and 0 <= look["corner"] <= 40


def safe_theme(theme) -> bool:
    from engines.loom.theme import CUTS, LAYOUTS, PALETTES, TYPE

    if theme is None:
        return True
    try:
        return (theme["layout"] in LAYOUTS and theme["palette"] in PALETTES and theme["type"] in TYPE and isinstance(theme["seed"], int)
                and all(len(entry) == 2 and all(_words(part, 400) for part in entry) for entry in theme["nav"])
                and ("colours" not in theme or len(theme["colours"]) == 5 and all(COLOUR.fullmatch(colour) for colour in theme["colours"]))
                and ("sigil" not in theme or bool(SIGIL.fullmatch(theme["sigil"])))
                and theme.get("cut", "plain") in CUTS and ("habits" not in theme or _habits(theme["habits"])))
    except (KeyError, TypeError):
        return False


def safe_genesis(genesis) -> bool:
    """Whether a universe is made of what universes are made of. Its rules hold patterns, which are only taken if they are the
    ones GENESIS writes: a pattern can be made that takes a lifetime to match."""
    from engines.genesis.survey import CANNOT, UNLESS

    try:
        body = [part for key in ("institutions", "people") for part in genesis[key]] + genesis.get("peoples", [])
        look, checks = genesis.get("identity"), genesis.get("checks", {})
        return (all(_words(genesis[key]) for key in ("premise", "voice", "style")) and all(map(_words, genesis["laws"])) and len(genesis["laws"]) <= 40
                and all(_words(part["name"], 200) and _words(part["role"]) for part in body) and len(body) <= 200
                and all(isinstance(event["year"], int) and _words(event["event"]) for event in genesis["history"])
                and all(map(_words, [*genesis.get("technology", []), *genesis.get("customs", [])]))
                and (look is None or all(len(colours) == 5 and all(COLOUR.fullmatch(colour) for colour in colours) for colours in look["palettes"]) and 0 < len(look["palettes"]) < 20
                     and bool(SIGIL.fullmatch(look["sigil"])) and _habits(look))
                and set(checks) <= {"always", "aliases", "conditions", "spelling"} and all(map(_words, checks.get("always", [])))
                and all(_words(name, 200) and all(_words(other, 200) for other in others) for name, others in checks.get("aliases", {}).items())
                and all(one["cannot"] == CANNOT and one["unless"] == UNLESS and _words(one["who"], 200) and _words(one["law"]) and isinstance(one["since"], int)
                        for one in checks.get("conditions", []))
                and all(_spelling(rule) for rule in checks.get("spelling", [])))
    except (KeyError, TypeError, AttributeError):
        return False


def _spelling(rule: dict) -> bool:
    sign = rule["as"].removesuffix(r"\1")
    return len(sign) == 1 and rule["as"].endswith(r"\1") and rule["write"] in (rf"(\d[\d.,]*)\s?{re.escape(sign)}(?!\s?\d)", rf"{re.escape(sign)}\s+(\d)")


def _wash(table: str, row: dict, authored: frozenset = frozenset()) -> dict:
    """A row as it may be let in."""
    if table in ("pages", "editions"):
        row["html"], row["css"] = clean_html(row["html"], "nowhere.invalid"), clean_css(row["css"])
    if table == "drafts" and "html" in row["draft"]:
        row["draft"]["html"], row["draft"]["css"] = clean_html(row["draft"]["html"], "nowhere.invalid"), clean_css(row["draft"]["css"])
    if table in ("pages", "findings", "bookmarks"):
        try:
            if normalize(row["address"]) != row["address"]:
                raise BadAddress
        except BadAddress as error:
            raise Unusable("There is an address in this file that cannot be one.") from error
    if table == "sites" and not safe_theme(row["theme"]) or table == "universes" and row["id"] not in authored and not safe_genesis(row["genesis"]):
        raise Unusable("There is something in this file that ELSEWHERE did not write.")
    return row


def _put(db: psycopg.Connection, table: str, rows: Iterator[dict], columns: list[str]) -> int:
    if unknown := set(columns) - set(_columns(db, table)):
        raise Unusable(f"A newer version of ELSEWHERE made this file: nothing here is called {sorted(unknown)[0]}.")
    names = sql.SQL(", ").join(map(sql.Identifier, columns))
    into = sql.SQL("INSERT INTO {t} ({c}) OVERRIDING SYSTEM VALUE SELECT {c} FROM jsonb_populate_recordset(NULL::{t}, %s::jsonb)").format(t=sql.Identifier(table), c=names)
    batch, size, count = [], 0, 0

    def flush() -> None:
        nonlocal batch, size, count
        if batch:
            db.execute(into, (f"[{','.join(batch)}]",))
            count, batch, size = count + len(batch), [], 0

    for row in rows:
        batch.append(json.dumps(row, ensure_ascii=False))
        size += len(batch[-1])
        if len(batch) >= BATCH or size > 4 << 20:
            flush()
    flush()
    return count


def _history(universe: dict, facts: list[dict], happenings: list[dict], clock: dict | None) -> None:
    """The past of a universe has to follow from itself."""
    from engines.chronos import simulate
    from engines.chronos.world import setting

    if not clock:
        if happenings:
            raise Unusable("Something happened there without time passing, so this is not a universe ELSEWHERE made.")
        return
    try:
        told = simulate.replay(setting(universe, facts), happenings)
        if any(told[key] != clock["state"][key] for key in told if key not in ("queue", "day")) or clock["state"]["day"] != clock["day"]:
            raise ValueError
    except (ValueError, KeyError, TypeError, AttributeError) as error:
        raise Unusable("The past of this reality does not add up, so it was changed after it was packed.") from error


# Bringing one universe in

def bring_in(archive: Archive, path: Path, spoken_for: Callable[[str], bool] = lambda place: False) -> dict:
    """Adds a universe, or nothing at all. It arrives sealed. `spoken_for` says whether a place is kept for something else."""
    with Parcel(path, "universe") as parcel, archive.pool.connection() as db:
        manifest = parcel.manifest
        db.execute(sql.SQL("LOCK TABLE {} IN SHARE ROW EXCLUSIVE MODE").format(sql.SQL(", ").join(map(sql.Identifier, ("universes", *NUMBERED)))))
        if manifest["tables"].get("universes", {}).get("rows") != 1:
            raise Unusable("There is not exactly one reality in this file.")
        universe = next(iter(list(parcel.rows("universes"))))
        place, there = universe["id"], db.execute("SELECT id, name, seed FROM universes WHERE id = %s OR seed = %s", (universe["id"], universe["seed"])).fetchone()
        if there:
            same = (there["id"], there["seed"]) == (place, universe["seed"])
            raise Conflict(f"{there['name']} is here already, at {there['id']}. Nothing was changed." if same
                           else f"{there['name']} is at {there['id']}, so {universe['name']} cannot come in. Nothing was changed.")
        if spoken_for(place) or db.execute("SELECT 1 FROM signals WHERE universe_id = %s AND state = 'seeking'", (place,)).fetchone():
            raise Conflict(f"Something else is at {place}, or about to be. Nothing was changed.")
        by = {table: _shift(db, parcel, table) for table in NUMBERED if table in manifest["tables"]}

        def moved(table: str) -> Iterator[dict]:
            for row in parcel.rows(table):
                if table not in BY_PAGE and row["id" if table == "universes" else "universe_id"] != place:
                    raise Unusable("There is more than one reality in this file.")
                if table in by:
                    row["id"] += by[table]
                for column, other in POINTS.items():
                    if row.get(column):
                        row[column] += by.get(other, 0)
                if table == "events":
                    for key, other in (("page", "pages"), ("inhabitant", "inhabitants")):
                        if isinstance(row["payload"].get(key), int):
                            row["payload"][key] += by.get(other, 0)
                if table == "messages":
                    row["aside"] = None  # what came with a letter was from somewhere else
                yield _wash(table, row)

        try:
            for table in OF_UNIVERSE:
                if table in manifest["tables"]:
                    _put(db, table, moved(table), manifest["tables"][table]["columns"])
        except psycopg.errors.IntegrityError as error:
            raise Unusable("What is in this file does not fit together.") from error
        except (psycopg.errors.DataError, psycopg.errors.RaiseException) as error:
            raise Unusable("There is something in this file that cannot be.") from error
        _reset(db)
        kept = db.execute("SELECT * FROM universes WHERE id = %s", (place,)).fetchone()
        facts = db.execute("SELECT * FROM facts WHERE universe_id = %s AND page_id IS NULL AND made_by IS NULL ORDER BY id", (place,)).fetchall()
        _history(kept, facts, db.execute("SELECT * FROM happenings WHERE universe_id = %s ORDER BY seq", (place,)).fetchall(),
                 db.execute("SELECT * FROM clocks WHERE universe_id = %s", (place,)).fetchone())
    return {"id": place, "name": universe["name"]}


def _shift(db: psycopg.Connection, parcel: Parcel, table: str) -> int:
    """How far the numbers of a table are moved, so that none is given out twice."""
    try:
        least = min((row["id"] for row in parcel.rows(table)), default=1)
        if not isinstance(least, int):
            raise TypeError
    except (KeyError, TypeError) as error:
        raise Unusable("A row in this file is not what it should be.") from error
    most = db.execute(sql.SQL("SELECT coalesce(max(id), 0) AS n FROM {}").format(sql.Identifier(table))).fetchone()["n"]
    return most + 1 - least


def _reset(db: psycopg.Connection) -> None:
    """Goes on counting after the highest number there is."""
    for row in db.execute("""SELECT table_name AS t, column_name AS c FROM information_schema.columns
                             WHERE table_schema = 'public' AND is_identity = 'YES'""").fetchall():
        db.execute(sql.SQL("SELECT setval(pg_get_serial_sequence({}, {}), coalesce(max({}), 0) + 1, false) FROM {}").format(
            sql.Literal(row["t"]), sql.Literal(row["c"]), sql.Identifier(row["c"]), sql.Identifier(row["t"])))


# Putting a whole archive back

def _keeper(url: str) -> psycopg.Connection:
    """A connection beside the archive, from which databases can be made and renamed."""
    return psycopg.connect(make_conninfo(url, dbname="postgres"), autocommit=True, row_factory=dict_row)


def restore(archive: Archive, path: Path) -> dict:
    """Puts a backup in the place of the archive. The archive as it was is set aside under another name."""
    name, when = conninfo_to_dict(archive.url)["dbname"], stamp()
    fresh, aside = f"{name}_fresh_{when}", f"{name}_before_{when}"
    with Parcel(path, "archive") as parcel:
        if unknown := set(parcel.manifest["migrations"]) - set(Archive.known_migrations()):
            raise Unusable(f"A newer version of ELSEWHERE made this backup ({sorted(unknown)[-1]}). Bring this one up to date first.")
        with _keeper(archive.url) as server:
            server.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(fresh)))
        try:
            counts = _fill(make_conninfo(archive.url, dbname=fresh), parcel)
            with archive.pool.connection() as db:
                settings = db.execute("SELECT key, value::text AS value FROM preferences").fetchall()
            with psycopg.connect(make_conninfo(archive.url, dbname=fresh)) as db, db.cursor() as cursor:
                cursor.executemany("INSERT INTO preferences VALUES (%s, %s)", [(row["key"], row["value"]) for row in settings])
        except BaseException:
            _drop(archive.url, fresh)
            raise
    # Nothing has been touched up to here. From here on it takes a moment, and can be undone.
    archive.pool.close()
    try:
        with _keeper(archive.url) as server:
            for attempt in range(20):
                # A connection of ours that was only just being made may still turn up. Nobody else's is touched.
                server.execute("SELECT pg_terminate_backend(pid) FROM pg_stat_activity WHERE application_name = %s", (archive.mark,))
                others = server.execute("SELECT 1 FROM pg_stat_activity WHERE datname = %s AND backend_type = 'client backend' AND application_name <> %s", (name, archive.mark)).fetchone()
                try:
                    server.execute(sql.SQL("ALTER DATABASE {} RENAME TO {}").format(sql.Identifier(name), sql.Identifier(aside)))
                    break
                except psycopg.errors.ObjectInUse:
                    if others or attempt == 19:
                        raise
                    time.sleep(0.25)
            try:
                server.execute(sql.SQL("ALTER DATABASE {} RENAME TO {}").format(sql.Identifier(fresh), sql.Identifier(name)))
            except BaseException:
                server.execute(sql.SQL("ALTER DATABASE {} RENAME TO {}").format(sql.Identifier(aside), sql.Identifier(name)))
                raise
    except psycopg.errors.ObjectInUse as error:
        _drop(archive.url, fresh)
        raise Unusable("Another program is using the archive, so it was left as it is. Close that program and try again.") from error
    finally:
        archive.reopen()
    return {"set_aside": aside, "rows": sum(counts.values()), "universes": counts.get("universes", 0)}


def _fill(url: str, parcel: Parcel) -> dict[str, int]:
    then, counts = Archive(url), {}
    authored = frozenset(path.stem[:7] for path in Archive.handcrafted())
    then.pool.open(wait=True, timeout=15)
    try:
        then.migrate(only=set(parcel.manifest["migrations"]))
        with then.pool.connection() as db:
            try:
                for table in ORDER:
                    if table in parcel.manifest["tables"]:
                        counts[table] = _put(db, table, (_wash(table, row, authored) for row in parcel.rows(table)), parcel.manifest["tables"][table]["columns"])
            except psycopg.errors.IntegrityError as error:
                raise Unusable("What is in this backup does not fit together.") from error
            except (psycopg.errors.DataError, psycopg.errors.RaiseException) as error:
                raise Unusable("There is something in this backup that cannot be.") from error
            _reset(db)
            for universe in db.execute("SELECT * FROM universes ORDER BY id").fetchall():
                place = (universe["id"],)
                if "happenings" in counts:
                    _history(universe, db.execute("SELECT * FROM facts WHERE universe_id = %s AND page_id IS NULL AND made_by IS NULL ORDER BY id", place).fetchall(),
                             db.execute("SELECT * FROM happenings WHERE universe_id = %s ORDER BY seq", place).fetchall(),
                             db.execute("SELECT * FROM clocks WHERE universe_id = %s", place).fetchone())
        then.migrate()
        with then.pool.connection() as db:
            db.execute("ANALYZE")
    finally:
        then.close()
    return counts


def _drop(url: str, name: str) -> None:
    with _keeper(url) as server:
        server.execute(sql.SQL("DROP DATABASE IF EXISTS {} WITH (FORCE)").format(sql.Identifier(name)))


def set_aside(archive: Archive) -> list[dict]:
    """Archives that a restoration has taken the place of."""
    name = conninfo_to_dict(archive.url)["dbname"]
    with _keeper(archive.url) as server:
        found = server.execute("SELECT datname AS name, pg_database_size(oid) AS bytes FROM pg_database WHERE starts_with(datname, %s) ORDER BY datname DESC", (f"{name}_before_",)).fetchall()
    return [row for row in found if re.fullmatch(rf"{re.escape(name)}_before_\d{{14}}", row["name"])]


def discard(archive: Archive, name: str) -> bool:
    if name not in {row["name"] for row in set_aside(archive)}:
        return False
    _drop(archive.url, name)
    return True


# The folder

class Shelf:
    """Where backups are kept on this computer."""

    AUTOMATIC, KEEP, EVERY = "auto-", 5, 7 * 24 * 3600

    def __init__(self, archive: Archive, folder: Path):
        self.archive, self.folder, self.lock = archive, folder, threading.Lock()

    def path(self, name: str) -> Path:
        """Of a file in the folder, whatever the name says."""
        if not NAME.fullmatch(name) or not (self.folder / name).is_file():
            raise Unusable("There is no such backup.")
        return self.folder / name

    def list(self) -> list[dict]:
        if not self.folder.is_dir():
            return []
        files = [file for file in self.folder.iterdir() if NAME.fullmatch(file.name) and file.is_file()]
        return [{"name": file.name, "bytes": file.stat().st_size, "made_at": datetime.fromtimestamp(file.stat().st_mtime, timezone.utc).isoformat(timespec="seconds"),
                 "automatic": file.name.startswith(self.AUTOMATIC)} for file in sorted(files, key=lambda file: -file.stat().st_mtime)]

    def make(self, automatic: bool = False) -> dict:
        with self.lock:
            name = f"{self.AUTOMATIC if automatic else ''}{stamp()}.elsewhere"
            try:
                manifest = back_up(self.archive, self.folder / name)
            except OSError as error:
                raise Unusable(f"The backup could not be written: {error.strerror or error}.") from error
            with Parcel(self.folder / name, "archive") as parcel:
                parcel.check()  # a backup nobody has read is only a hope
            if automatic:
                for old in [one for one in self.list() if one["automatic"]][self.KEEP:]:
                    (self.folder / old["name"]).unlink(missing_ok=True)
            return {"name": name, "bytes": (self.folder / name).stat().st_size, "rows": sum(table["rows"] for table in manifest["tables"].values())}

    def remove(self, name: str) -> None:
        self.path(name).unlink()

    def when_due(self) -> None:
        """Once a week, if there is anything in the archive that somebody could miss."""
        newest = max((file.stat().st_mtime for file in self.folder.glob("*.elsewhere")), default=0) if self.folder.is_dir() else 0
        if datetime.now().timestamp() - newest < self.EVERY:
            return
        with self.archive.pool.connection() as db:
            if not db.execute("SELECT EXISTS (SELECT 1 FROM pages) OR (SELECT count(*) FROM universes) > 1 AS any").fetchone()["any"]:
                return
        try:
            log.info("made a backup: %s", self.make(automatic=True)["name"])
        except Exception:
            log.exception("the weekly backup could not be made")
