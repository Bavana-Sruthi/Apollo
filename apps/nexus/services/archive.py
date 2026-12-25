"""ARCHIVE: the database. Saved pages are the truth; nothing regenerates them."""
import re
import secrets
from collections.abc import Callable, Sequence
from contextlib import contextmanager
from decimal import Decimal
from pathlib import Path

import psycopg
import yaml
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from models.drafts import Claim
from services.settings import ROOT


def _vector(values: Sequence[float] | None) -> str | None:
    return values and "[" + ",".join(f"{value:.6f}" for value in values) + "]"


class Archive:
    def __init__(self, url: str):
        self.url = url
        self.mark = f"elsewhere-{secrets.token_hex(6)}"  # by which the database tells our connections from those of others
        self.pool = self._pool()

    def _pool(self) -> ConnectionPool:
        # The check replaces connections that died with a restarted database.
        return ConnectionPool(self.url, kwargs={"row_factory": dict_row, "application_name": self.mark}, open=False, max_size=10, check=ConnectionPool.check_connection)

    def open(self, before_change: Callable[[], object] | None = None) -> None:
        """`before_change` is called if the tables of an archive that is in use are about to change."""
        self.pool.open(wait=True, timeout=15)
        if before_change and self.behind():
            before_change()
        self.migrate()
        self.load_handcrafted()

    def close(self) -> None:
        self.pool.close()

    def reopen(self) -> None:
        """After the database has been replaced by another of the same name."""
        self.pool = self._pool()
        self.open()

    # Setup

    @staticmethod
    def known_migrations() -> list[str]:
        return sorted(path.name for path in (ROOT / "database" / "migrations").glob("*.sql"))

    @staticmethod
    def handcrafted() -> list[Path]:
        return sorted((ROOT / "universes" / "handcrafted").glob("*.yaml"))

    def _done(self, db) -> set[str]:
        there = db.execute("SELECT to_regclass('schema_migrations') AS t").fetchone()["t"]
        return {row["name"] for row in db.execute("SELECT name FROM schema_migrations")} if there else set()

    def behind(self) -> bool:
        """Whether this archive was in use before some of the migrations there are now."""
        with self.pool.connection() as db:
            done = self._done(db)
        return bool(done) and bool(set(self.known_migrations()) - done)

    def migrate(self, only: set[str] | None = None) -> None:
        """All that are missing, or none of them. An archive a newer version has changed is not opened."""
        with self.pool.connection() as db:
            db.execute("SELECT pg_advisory_xact_lock(727)")
            db.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY)")
            done = self._done(db)
            if newer := done - set(self.known_migrations()):
                raise RuntimeError(f"A newer version of ELSEWHERE has used this archive ({sorted(newer)[-1]}). Use that one, or restore a backup.")
            for name in self.known_migrations():
                if name not in done and (only is None or name in only):
                    db.execute((ROOT / "database" / "migrations" / name).read_text(encoding="utf-8"))
                    db.execute("INSERT INTO schema_migrations VALUES (%s)", (name,))

    def load_handcrafted(self) -> None:
        """Adds authored universes once. An existing universe is never rewritten."""
        for path in self.handcrafted():
            world = yaml.safe_load(path.read_text(encoding="utf-8"))
            facts, sites = world.pop("facts"), world.pop("sites")
            columns = ("id", "name", "tagline", "year", "seed", "stability", "entry_address")
            row = {key: world.pop(key) for key in columns}
            self.add_universe({**row, "genesis": world}, sites, facts, path.name)

    def add_universe(self, row: dict, sites: list[dict], facts: list, source: str) -> bool:
        """The whole universe or none of it. False if its place is taken."""
        with self.pool.connection() as db:
            added = db.execute(
                """INSERT INTO universes (id, name, tagline, year, seed, stability, entry_address, genesis)
                   VALUES (%(id)s, %(name)s, %(tagline)s, %(year)s, %(seed)s, %(stability)s,
                           %(entry_address)s, %(genesis)s)
                   ON CONFLICT DO NOTHING RETURNING id""",
                {**row, "genesis": Jsonb(row["genesis"])},
            ).fetchone()
            if not added:
                return False
            with db.cursor() as cursor:
                cursor.executemany(
                    """INSERT INTO sites (universe_id, host, name, description, style_notes)
                       VALUES (%s, %s, %s, %s, %s)""",
                    [(row["id"], s["host"], s["name"], s["description"], s["style_notes"]) for s in sites],
                )
                cursor.executemany(
                    """INSERT INTO facts (universe_id, subject, attribute, value, statement)
                       VALUES (%s, %s, %s, %s, %s)""",
                    [(row["id"], *map(str, fact)) for fact in facts],
                )
            self._event(db, row["id"], "universe.created", {"source": source})
            return True

    # Signals: universes being looked for

    def add_signal(self, universe_id: str, seed: int, wish: str) -> dict:
        with self.pool.connection() as db:
            return db.execute("INSERT INTO signals (universe_id, seed, wish) VALUES (%s, %s, %s) RETURNING *",
                              (universe_id, seed, wish)).fetchone()

    def signal(self, signal_id: int) -> dict | None:
        with self.pool.connection() as db:
            return db.execute("SELECT * FROM signals WHERE id = %s", (signal_id,)).fetchone()

    def signal_at(self, universe_id: str) -> dict | None:
        with self.pool.connection() as db:
            return db.execute("SELECT * FROM signals WHERE universe_id = %s ORDER BY id DESC LIMIT 1", (universe_id,)).fetchone()

    def signals_seeking(self) -> list[dict]:
        with self.pool.connection() as db:
            return db.execute("SELECT * FROM signals WHERE state = 'seeking' ORDER BY id").fetchall()

    def keep_reading(self, signal_id: int, found: dict) -> None:
        with self.pool.connection() as db:
            db.execute("UPDATE signals SET found = %s WHERE id = %s AND state = 'seeking'", (Jsonb(found), signal_id))

    def end_signal(self, signal_id: int, state: str, problem: str | None = None) -> None:
        with self.pool.connection() as db:
            db.execute("""UPDATE signals SET state = %s, problem = %s, found = CASE WHEN %s = 'released' THEN '{}' ELSE found END
                          WHERE id = %s AND state = 'seeking'""", (state, problem, state, signal_id))

    def take_up(self, signal_id: int, found: dict) -> dict | None:
        """Goes on with a signal that was lost, from what had come through. None if it was not lost, or somebody is looking there already."""
        try:
            with self.pool.connection() as db:
                return db.execute("""UPDATE signals SET state = 'seeking', problem = NULL, tries = tries + 1, found = %s
                                     WHERE id = %s AND state = 'lost' RETURNING *""", (Jsonb(found), signal_id)).fetchone()
        except psycopg.errors.UniqueViolation:
            return None

    def keep_trying(self, signal_id: int, found: dict) -> dict | None:
        """The same, before anybody has heard that it was lost. None if it was let go meanwhile."""
        with self.pool.connection() as db:
            return db.execute("UPDATE signals SET tries = tries + 1, found = %s WHERE id = %s AND state = 'seeking' RETURNING *", (Jsonb(found), signal_id)).fetchone()

    def universe_names(self) -> list[str]:
        with self.pool.connection() as db:
            return [row["name"] for row in db.execute("SELECT name FROM universes")]

    # Bookmarks

    def bookmarks(self, universe_id: str) -> list[dict]:
        with self.pool.connection() as db:
            return db.execute("SELECT address, title, created_at FROM bookmarks WHERE universe_id = %s ORDER BY created_at DESC, address", (universe_id,)).fetchall()

    def bookmark(self, universe_id: str, address: str, title: str, kept: bool) -> None:
        with self.pool.connection() as db:
            if kept:
                db.execute("""INSERT INTO bookmarks (universe_id, address, title) VALUES (%s, %s, %s)
                              ON CONFLICT (universe_id, address) DO UPDATE SET title = excluded.title""", (universe_id, address, title))
            else:
                db.execute("DELETE FROM bookmarks WHERE universe_id = %s AND address = %s", (universe_id, address))

    def suggestions(self, universe_id: str, typed: str, limit: int = 8) -> list[dict]:
        """What somebody may be about to type: where they have been before where they could go, and best of all what they have marked."""
        like = "%" + re.sub(r"([%_\\])", r"\\\1", typed.strip().lower()) + "%"
        with self.pool.connection() as db:
            return db.execute(
                """SELECT DISTINCT ON (rank, seen, what) kind, what, title FROM (
                       SELECT DISTINCT ON (what) * FROM (
                           SELECT 1 AS rank, 'bookmark' AS kind, address AS what, title, -extract(epoch FROM created_at) AS seen FROM bookmarks WHERE universe_id = %(u)s
                           UNION ALL SELECT 2, 'page', p.address, p.title, -(SELECT count(*) FROM visits v WHERE v.page_id = p.id) FROM pages p WHERE p.universe_id = %(u)s
                           UNION ALL SELECT 3, 'site', host, name, id FROM sites WHERE universe_id = %(u)s
                           UNION ALL SELECT 4, 'search', query, '', -max(id) FROM searches WHERE universe_id = %(u)s GROUP BY query
                       ) every WHERE lower(what) LIKE %(like)s OR lower(title) LIKE %(like)s ORDER BY what, rank) best
                   ORDER BY rank, seen, what LIMIT %(limit)s""", {"u": universe_id, "like": like, "limit": limit}).fetchall()

    def size(self) -> dict:
        with self.pool.connection() as db:
            return db.execute("""SELECT pg_database_size(current_database()) AS bytes, current_setting('server_version') AS version, (SELECT count(*) FROM universes) AS universes,
                                 (SELECT count(*) FROM pages) AS pages, (SELECT count(*) FROM drafts) AS drafts, (SELECT count(*) FROM messages) AS messages""").fetchone()

    def clear_drafts(self) -> int:
        """Pages nobody has asked for. They are written again if somebody does."""
        with self.pool.connection() as db:
            return db.execute("DELETE FROM drafts").rowcount

    # Reading

    def universes(self) -> list[dict]:
        with self.pool.connection() as db:
            return db.execute(
                """SELECT u.id, u.name, u.tagline, u.year, u.stability, u.entry_address,
                          u.genesis->'identity' AS identity,
                          (SELECT count(*) FROM pages p WHERE p.universe_id = u.id) AS pages,
                          (SELECT max(visited_at) FROM visits v WHERE v.universe_id = u.id) AS last_visited
                   FROM universes u WHERE NOT hidden ORDER BY u.id""").fetchall()

    def universe(self, universe_id: str) -> dict | None:
        with self.pool.connection() as db:
            return db.execute("SELECT * FROM universes WHERE id = %s", (universe_id,)).fetchone()

    def sites(self, universe_id: str) -> list[dict]:
        with self.pool.connection() as db:
            return db.execute(
                "SELECT host, name, description FROM sites WHERE universe_id = %s ORDER BY id",
                (universe_id,)).fetchall()

    def page(self, universe_id: str, address: str) -> dict | None:
        with self.pool.connection() as db:
            return db.execute(
                """SELECT p.*, s.name AS site_name, s.theme AS site_theme, e.day FROM pages p JOIN sites s ON s.id = p.site_id
                   JOIN editions e ON e.page_id = p.id AND e.edition = p.edition
                   WHERE p.universe_id = %s AND p.address = %s""", (universe_id, address)).fetchone()

    def history(self, universe_id: str, limit: int = 100) -> list[dict]:
        with self.pool.connection() as db:
            return db.execute(
                """SELECT p.address, p.title, s.name AS site_name, v.visited_at
                   FROM visits v JOIN pages p ON p.id = v.page_id JOIN sites s ON s.id = p.site_id
                   WHERE v.universe_id = %s ORDER BY v.visited_at DESC, v.id DESC LIMIT %s""",
                (universe_id, limit)).fetchall()

    def founding_facts(self, universe_id: str) -> list[dict]:
        with self.pool.connection() as db:
            return db.execute(
                """SELECT subject, attribute, value, statement FROM facts
                   WHERE universe_id = %s AND page_id IS NULL AND until IS NULL ORDER BY id""", (universe_id,)).fetchall()

    def first_facts(self, universe_id: str) -> list[dict]:
        """What was true when the universe was found, whether or not it still is."""
        with self.pool.connection() as db:
            return db.execute(
                """SELECT subject, attribute, value, statement FROM facts
                   WHERE universe_id = %s AND page_id IS NULL AND made_by IS NULL ORDER BY id""", (universe_id,)).fetchall()

    def discovered_facts(self, universe_id: str, about: str, host: str, limit: int = 40) -> list[dict]:
        """Facts from earlier pages: best text matches first, then this site's, then newest."""
        with self.pool.connection() as db:
            return db.execute(
                """WITH q AS (SELECT replace(plainto_tsquery('english', %(about)s)::text, '&', '|')::tsquery AS query)
                   SELECT f.subject, f.attribute, f.value, f.statement
                   FROM facts f JOIN pages p ON p.id = f.page_id JOIN sites s ON s.id = p.site_id, q
                   WHERE f.universe_id = %(universe)s AND f.until IS NULL
                   ORDER BY ts_rank(f.search, q.query) DESC, (s.host = %(host)s) DESC, f.id DESC
                   LIMIT %(limit)s""",
                {"about": about, "universe": universe_id, "host": host, "limit": limit}).fetchall()

    def facts_with_keys(self, universe_id: str, claims: list[Claim]) -> dict[tuple[str, str], dict]:
        with self.pool.connection() as db:
            rows = db.execute(
                """SELECT f.subject, f.attribute, f.value, f.statement FROM facts f
                   JOIN unnest(%s::text[], %s::text[]) AS c(subject, attribute)
                     ON lower(f.subject) = lower(c.subject) AND lower(f.attribute) = lower(c.attribute)
                   WHERE f.universe_id = %s AND f.until IS NULL""",
                ([c.subject for c in claims], [c.attribute for c in claims], universe_id)).fetchall()
        return {(r["subject"].lower(), r["attribute"].lower()): r for r in rows}

    def surroundings(self, universe_id: str, address: str) -> dict:
        """What the rest of the universe already implies about an unwritten page."""
        host = address.partition("/")[0]
        with self.pool.connection() as db:
            return {
                "site": db.execute(
                    "SELECT * FROM sites WHERE universe_id = %s AND host = %s", (universe_id, host)).fetchone(),
                "sibling": db.execute(
                    """SELECT p.address, p.title, p.css, p.html FROM pages p JOIN sites s ON s.id = p.site_id
                       WHERE p.universe_id = %s AND s.host = %s ORDER BY p.id LIMIT 1""",
                    (universe_id, host)).fetchone(),
                "inbound": db.execute(
                    """SELECT p.address, p.title, l.label FROM links l JOIN pages p ON p.id = l.page_id
                       WHERE p.universe_id = %s AND l.target_address = %s ORDER BY p.id LIMIT 8""",
                    (universe_id, address)).fetchall(),
                "others": db.execute(
                    """SELECT host, name, description FROM sites WHERE universe_id = %s AND host <> %s
                       ORDER BY id LIMIT 12""", (universe_id, host)).fetchall(),
                "pages": db.execute(
                    """SELECT address, title FROM pages WHERE universe_id = %s ORDER BY id DESC LIMIT 40""",
                    (universe_id,)).fetchall(),
                "lately": db.execute(
                    """SELECT h.day, h.weight, h.statement, h.about, c.day AS today FROM happenings h JOIN clocks c USING (universe_id)
                       WHERE h.universe_id = %s AND h.weight > 0 AND h.day > c.day - 400 ORDER BY h.seq DESC LIMIT 40""",
                    (universe_id,)).fetchall(),
                "listing": db.execute(
                    """SELECT title, words FROM findings
                       WHERE universe_id = %(u)s AND address = %(a)s AND reached
                         AND NOT EXISTS (SELECT 1 FROM pages WHERE universe_id = %(u)s AND address = %(a)s)""",
                    {"u": universe_id, "a": address}).fetchone(),
            }

    # Writing

    def save_page(self, universe_id: str, address: str, *, site_name: str, site_description: str, title: str,
                  css: str, html: str, model: str, links: dict[str, str], claims: list[Claim],
                  dropped: list[dict], content: dict | None = None, theme: dict | None = None) -> None:
        """Page, links, facts and event land together or not at all."""
        host = address.partition("/")[0]
        with self.pool.connection() as db:
            db.execute(
                """INSERT INTO sites (universe_id, host, name, description) VALUES (%s, %s, %s, %s)
                   ON CONFLICT DO NOTHING""", (universe_id, host, site_name, site_description))
            if theme:
                db.execute("UPDATE sites SET theme = %s WHERE universe_id = %s AND host = %s AND theme IS NULL",
                           (Jsonb(theme), universe_id, host))
            page_id = db.execute(
                """INSERT INTO pages (universe_id, site_id, address, title, css, html, model)
                   SELECT %s, id, %s, %s, %s, %s, %s FROM sites WHERE universe_id = %s AND host = %s
                   RETURNING id""",
                (universe_id, address, title, css, html, model, universe_id, host)).fetchone()["id"]
            self._add_edition(db, page_id, 1, title, css, html, content, links, model)
            self._set_links(db, page_id, links)
            self._add_facts(db, universe_id, page_id, claims)
            db.execute("DELETE FROM drafts WHERE universe_id = %s AND address = %s", (universe_id, address))
            self._event(db, universe_id, "page.discovered", {"address": address, "dropped_claims": dropped})

    @staticmethod
    def _add_edition(db, page_id, number, title, css, html, content, links, model) -> None:
        db.execute(
            """INSERT INTO editions (page_id, edition, title, css, html, content, links, model, day)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s,
                       coalesce((SELECT c.day FROM clocks c JOIN pages p ON p.universe_id = c.universe_id WHERE p.id = %s), 0))""",
            (page_id, number, title, css, html, Jsonb(content) if content else None, Jsonb(links), model, page_id))

    @staticmethod
    def _set_links(db, page_id: int, links: dict[str, str]) -> None:
        db.execute("DELETE FROM links WHERE page_id = %s", (page_id,))
        with db.cursor() as cursor:
            cursor.executemany("INSERT INTO links VALUES (%s, %s, %s)",
                               [(page_id, target, label) for target, label in links.items()])

    @staticmethod
    def _add_facts(db, universe_id: str, page_id: int, claims: list[Claim]) -> None:
        """Facts are only ever added. If a point is already settled, the first word on it stands."""
        with db.cursor() as cursor:
            cursor.executemany(
                """INSERT INTO facts (universe_id, subject, attribute, value, statement, page_id, since)
                   VALUES (%s, %s, %s, %s, %s, %s, (SELECT day FROM clocks WHERE universe_id = %s)) ON CONFLICT DO NOTHING""",
                [(universe_id, c.subject, c.attribute, c.value, c.statement, page_id, universe_id) for c in claims])

    # Editions

    def editions(self, page_id: int) -> list[dict]:
        with self.pool.connection() as db:
            return db.execute(
                "SELECT edition, title, day, created_at FROM editions WHERE page_id = %s ORDER BY edition DESC",
                (page_id,)).fetchall()

    def facts_from(self, page_id: int) -> list[dict]:
        with self.pool.connection() as db:
            return db.execute("SELECT subject, attribute, value, statement FROM facts WHERE page_id = %s AND until IS NULL ORDER BY id",
                              (page_id,)).fetchall()

    def save_edition(self, universe_id: str, page_id: int, *, title: str, css: str, html: str, model: str,
                     links: dict[str, str], claims: list[Claim], dropped: list[dict], content: dict | None) -> None:
        """Adds an edition and shows it. Earlier editions and every fact stay."""
        with self.pool.connection() as db:
            db.execute("SELECT 1 FROM pages WHERE id = %s FOR UPDATE", (page_id,))
            number = db.execute("SELECT max(edition) + 1 AS n FROM editions WHERE page_id = %s", (page_id,)).fetchone()["n"]
            self._add_edition(db, page_id, number, title, css, html, content, links, model)
            self._add_facts(db, universe_id, page_id, claims)
            self._show(db, page_id, number)
            self._event(db, universe_id, "page.rewritten",
                        {"page": page_id, "edition": number, "dropped_claims": dropped})

    def show_edition(self, universe_id: str, page_id: int, number: int) -> bool:
        with self.pool.connection() as db:
            if not self._show(db, page_id, number):
                return False
            self._event(db, universe_id, "page.edition_shown", {"page": page_id, "edition": number})
            return True

    def _show(self, db, page_id: int, number: int) -> bool:
        shown = db.execute(
            """UPDATE pages p SET edition = e.edition, title = e.title, css = e.css, html = e.html, model = e.model
               FROM editions e WHERE p.id = %s AND e.page_id = p.id AND e.edition = %s RETURNING e.links""",
            (page_id, number)).fetchone()
        if shown:
            self._set_links(db, page_id, shown["links"])
        return bool(shown)

    # Drafts

    def links_from(self, page_id: int) -> list[str]:
        with self.pool.connection() as db:
            return [row["target_address"] for row in db.execute(
                "SELECT target_address FROM links WHERE page_id = %s", (page_id,))]

    def save_draft(self, universe_id: str, address: str, draft: dict) -> None:
        with self.pool.connection() as db:
            db.execute("""INSERT INTO drafts (universe_id, address, draft) VALUES (%s, %s, %s)
                          ON CONFLICT DO NOTHING""", (universe_id, address, Jsonb(draft)))

    def draft(self, universe_id: str, address: str) -> dict | None:
        with self.pool.connection() as db:
            row = db.execute("SELECT draft FROM drafts WHERE universe_id = %s AND address = %s",
                             (universe_id, address)).fetchone()
        return row and row["draft"]

    def unwritten(self, universe_id: str, addresses: list[str]) -> list[str]:
        """Those with neither a page nor a draft, in the same order."""
        with self.pool.connection() as db:
            done = {row["address"] for row in db.execute(
                """SELECT address FROM pages WHERE universe_id = %(u)s AND address = ANY(%(a)s)
                   UNION SELECT address FROM drafts WHERE universe_id = %(u)s AND address = ANY(%(a)s)""",
                {"u": universe_id, "a": addresses})}
        return [address for address in addresses if address not in done]

    def record_visit(self, universe_id: str, page_id: int) -> None:
        with self.pool.connection() as db:
            db.execute("INSERT INTO visits (universe_id, page_id) VALUES (%s, %s)", (universe_id, page_id))

    @staticmethod
    def _event(db: psycopg.Connection, universe_id: str, kind: str, payload: dict) -> None:
        db.execute("INSERT INTO events (universe_id, type, payload) VALUES (%s, %s, %s)",
                   (universe_id, kind, Jsonb(payload)))

    @contextmanager
    def writing(self, universe_id: str, address: str):
        """One writer per address. Uses its own connection because it is held for
        as long as the model takes, which would starve the pool."""
        with psycopg.connect(self.url, autocommit=True) as db:
            db.execute("SELECT pg_advisory_lock(hashtextextended(%s, 0))", (f"{universe_id} {address}",))
            yield  # closing the connection releases the lock

    # Searching. Every query names its universe, and the database refuses rows that belong to two.

    def known_facts(self, universe_id: str) -> list[dict]:
        """The founding facts, then the newest of the others."""
        with self.pool.connection() as db:
            return db.execute(
                """SELECT subject, attribute, value, statement FROM facts WHERE universe_id = %s AND until IS NULL
                   ORDER BY page_id IS NOT NULL, CASE WHEN page_id IS NULL THEN id ELSE -id END LIMIT 400""",
                (universe_id,)).fetchall()

    def unindexed(self, universe_id: str, with_meaning: bool, limit: int) -> list[dict]:
        """Up to `limit` pages whose shown edition is not the one in the index, and addresses it has not heard of.
        `html` is null for whatever nobody has opened."""
        with self.pool.connection() as db:
            pages = db.execute(
                """SELECT p.address, p.id AS page_id, p.edition, p.title, s.name AS site_name, '' AS words, p.html
                   FROM pages p JOIN sites s ON s.id = p.site_id
                   LEFT JOIN findings f ON f.universe_id = p.universe_id AND f.address = p.address
                   WHERE p.universe_id = %s AND (f.edition IS DISTINCT FROM p.edition OR (%s AND f.meaning IS NULL))
                   ORDER BY p.id DESC LIMIT %s""",
                (universe_id, with_meaning, limit)).fetchall()
            if len(pages) == limit:
                return pages
            others = db.execute(
                """WITH heard AS (
                       SELECT s.host AS address, s.name AS title, s.name AS site_name, s.description AS words, 0 AS turn
                       FROM sites s WHERE s.universe_id = %(u)s
                         -- Known only for a page ORACLE came across, which is listed itself.
                         AND NOT EXISTS (SELECT 1 FROM findings f WHERE f.universe_id = s.universe_id AND f.reached AND f.happening IS NULL
                                         AND split_part(f.address, '/', 1) = s.host)
                       UNION ALL
                       SELECT l.target_address, l.label, coalesce(s.name, split_part(l.target_address, '/', 1)),
                              coalesce(s.description || ' ', '') || 'Linked from ' || p.title || '.', p.id
                       FROM links l JOIN pages p ON p.id = l.page_id
                       LEFT JOIN sites s ON s.universe_id = p.universe_id AND s.host = split_part(l.target_address, '/', 1)
                       WHERE p.universe_id = %(u)s AND l.label <> ''
                       UNION ALL
                       SELECT f.address, f.title, f.site_name, f.words, -1 FROM findings f
                       WHERE f.universe_id = %(u)s AND f.meaning IS NULL AND %(m)s)
                   SELECT DISTINCT ON (h.address) h.address, NULL::bigint AS page_id, NULL::int AS edition, h.title, h.site_name,
                          h.words, NULL AS html
                   FROM heard h
                   WHERE NOT EXISTS (SELECT 1 FROM pages p WHERE p.universe_id = %(u)s AND p.address = h.address)
                     AND NOT EXISTS (SELECT 1 FROM findings f WHERE f.universe_id = %(u)s AND f.address = h.address
                                     AND (f.meaning IS NOT NULL OR NOT %(m)s))
                   ORDER BY h.address, h.turn LIMIT %(n)s""", {"u": universe_id, "m": with_meaning, "n": limit - len(pages)}).fetchall()
        return pages + others

    def index(self, universe_id: str, rows: list[dict]) -> None:
        with self.pool.connection() as db, db.cursor() as cursor:
            cursor.executemany(
                """INSERT INTO findings (universe_id, address, page_id, edition, title, site_name, words, meaning)
                   VALUES (%(u)s, %(address)s, %(page_id)s, %(edition)s, %(title)s, %(site_name)s, %(words)s, %(meaning)s::vector)
                   ON CONFLICT (universe_id, address) DO UPDATE SET page_id = excluded.page_id, edition = excluded.edition,
                       title = excluded.title, site_name = excluded.site_name, words = excluded.words, meaning = excluded.meaning
                   -- Somebody may have opened and indexed it since this row was read.
                   WHERE excluded.page_id IS NOT NULL OR findings.page_id IS NULL""",
                [{**row, "u": universe_id, "meaning": _vector(row["meaning"])} for row in rows])

    def matches(self, universe_id: str, *, strict: str, words: list[str], names: list[str], beginnings: list[str],
                barred: str, host: str | None, meaning: Sequence[float] | None, alike: float, latest: bool = False, most: int = 100) -> list[dict]:
        """The best matches of each kind. `words` and `names` hold a score for each term, 0 if it is absent,
        `having_words` and `having_names` how many entries have it, and `known` how many there are."""
        with self.pool.connection() as db:
            return db.execute(
                """WITH q AS MATERIALIZED (
                       SELECT websearch_to_tsquery('english', %(strict)s) AS strict, websearch_to_tsquery('english', %(barred)s) AS barred,
                              ARRAY(SELECT websearch_to_tsquery('english', term) FROM unnest(%(words)s::text[])
                                    WITH ORDINALITY AS t(term, n) ORDER BY n) AS words,
                              ARRAY(SELECT websearch_to_tsquery('english', term) FROM unnest(%(names)s::text[])
                                    WITH ORDINALITY AS t(term, n) ORDER BY n)
                              || ARRAY(SELECT to_tsquery('simple', term) FROM unnest(%(starts)s::text[])
                                    WITH ORDINALITY AS t(term, n) ORDER BY n) AS names),
                   -- Each term has its own shortlist, so that a common word cannot crowd out a rare one.
                   short AS (
                       SELECT best.id FROM q, unnest(q.words || q.names || q.strict) AS term, LATERAL (
                           SELECT f.id FROM findings f WHERE f.universe_id = %(u)s AND numnode(term) > 0 AND f.search @@ term
                             AND (%(host)s::text IS NULL OR split_part(f.address, '/', 1) = %(host)s)
                             AND NOT (numnode(q.barred) > 0 AND f.search @@ q.barred)
                           ORDER BY ts_rank('{0.3, 0.3, 0.5, 1}', f.search, term, 1) DESC, f.id LIMIT %(most)s) best
                       UNION
                       (SELECT f.id FROM findings f, q WHERE f.universe_id = %(u)s AND f.happening IS NOT NULL AND %(latest)s
                             AND (%(host)s::text IS NULL OR split_part(f.address, '/', 1) = %(host)s)
                             AND NOT (numnode(q.barred) > 0 AND f.search @@ q.barred)
                        ORDER BY f.happening DESC LIMIT 20)
                       UNION
                       (SELECT f.id FROM findings f, q WHERE f.universe_id = %(u)s
                             AND (%(host)s::text IS NULL OR split_part(f.address, '/', 1) = %(host)s)
                             AND NOT (numnode(q.barred) > 0 AND f.search @@ q.barred)
                             AND (1 - (f.meaning <=> %(meaning)s::vector) >= %(alike)s
                                  OR (%(everything)s AND %(host)s::text IS NOT NULL))
                        ORDER BY f.meaning <=> %(meaning)s::vector, f.id LIMIT %(most)s)),
                   counts AS MATERIALIZED (
                       SELECT (SELECT count(*) FROM findings f WHERE f.universe_id = %(u)s) AS known,
                              ARRAY(SELECT (SELECT count(*) FROM findings f WHERE f.universe_id = %(u)s AND f.search @@ term)
                                    FROM unnest(q.words) WITH ORDINALITY AS t(term, n) ORDER BY n) AS having_words,
                              ARRAY(SELECT (SELECT count(*) FROM findings f WHERE f.universe_id = %(u)s AND f.search @@ term)
                                    FROM unnest(q.names) WITH ORDINALITY AS t(term, n) ORDER BY n) AS having_names
                       FROM q),
                   scored AS (
                       SELECT f.id, f.address, f.title, f.site_name, f.page_id IS NOT NULL AS opened, counts.*,
                              (SELECT h.day FROM happenings h WHERE h.universe_id = f.universe_id AND h.seq = f.happening) AS happened,
                              CASE WHEN numnode(q.strict) > 0 AND f.search @@ q.strict
                                   THEN ts_rank_cd('{0.3, 0.3, 0.5, 1}', f.search, q.strict, 1) END AS exact,
                              ARRAY(SELECT ts_rank('{0.3, 0.3, 0.5, 1}', f.search, term, 1)
                                    FROM unnest(q.words) WITH ORDINALITY AS t(term, n) ORDER BY n) AS words,
                              ARRAY(SELECT ts_rank('{0.3, 0.3, 0.5, 1}', f.search, term, 1)
                                    FROM unnest(q.names) WITH ORDINALITY AS t(term, n) ORDER BY n) AS names,
                              1 - (f.meaning <=> %(meaning)s::vector) AS alike
                       FROM short JOIN findings f USING (id), q, counts)
                   SELECT id, address, title, site_name, opened, happened, known, having_words, having_names, exact, words, names,
                          CASE WHEN alike >= %(alike)s THEN alike END AS alike,
                          (SELECT count(*) FROM links l JOIN pages p ON p.id = l.page_id
                           WHERE p.universe_id = %(u)s AND l.target_address = scored.address) AS inbound
                   FROM scored""",
                {"u": universe_id, "strict": strict, "words": words, "names": [f'"{name}"' for name in names],
                 "starts": [f"{word}:*" for word in beginnings if word.isalnum()], "barred": barred, "most": most, "latest": latest,
                 "host": host, "meaning": _vector(meaning), "alike": alike, "everything": not strict}).fetchall()

    def excerpts(self, universe_id: str, ids: list[int], words: str) -> list[dict]:
        """What to show for each result, in the order given. Words that were looked for are in ⟦⟧."""
        with self.pool.connection() as db:
            return db.execute(
                """SELECT f.address, f.title, f.site_name, f.page_id IS NOT NULL AS opened,
                          ts_headline('english', f.words, websearch_to_tsquery('english', %s), 'StartSel=⟦, StopSel=⟧, ' ||
                                      CASE WHEN length(f.words) <= 300 THEN 'HighlightAll=true'
                                           ELSE 'MaxWords=34, MinWords=18, MaxFragments=2, FragmentDelimiter=" … "' END) AS excerpt
                   FROM unnest(%s::bigint[]) WITH ORDINALITY AS wanted(id, place) JOIN findings f ON f.id = wanted.id
                   WHERE f.universe_id = %s ORDER BY wanted.place""", (words, ids, universe_id)).fetchall()

    def record_search(self, universe_id: str, query: str, results: int) -> None:
        """Asking the same thing again right away, as a reload does, is not another search."""
        with self.pool.connection() as db:
            db.execute(
                """INSERT INTO searches (universe_id, query, results) SELECT %(u)s, %(q)s, %(n)s
                   WHERE %(q)s IS DISTINCT FROM (SELECT query FROM searches WHERE universe_id = %(u)s ORDER BY id DESC LIMIT 1)""",
                {"u": universe_id, "q": query, "n": results})

    def searches(self, universe_id: str, limit: int = 30) -> list[dict]:
        """What was looked for, latest first, each thing once."""
        with self.pool.connection() as db:
            return db.execute(
                """SELECT query, results, searched_at FROM (
                       SELECT DISTINCT ON (lower(query)) id, query, results, searched_at FROM searches
                       WHERE universe_id = %s ORDER BY lower(query), id DESC) latest
                   ORDER BY id DESC LIMIT %s""", (universe_id, limit)).fetchall()

    def has_reached(self, universe_id: str, key: str) -> bool:
        with self.pool.connection() as db:
            return bool(db.execute("SELECT 1 FROM reaches WHERE universe_id = %s AND query = %s", (universe_id, key)).fetchone())

    def save_reach(self, universe_id: str, key: str, finds: list[dict]) -> None:
        """New sites and what is known of their pages, all or nothing. Nothing that exists is changed."""
        with self.pool.connection() as db:
            if not db.execute("INSERT INTO reaches (universe_id, query) VALUES (%s, %s) ON CONFLICT DO NOTHING RETURNING 1",
                              (universe_id, key)).fetchone():
                return
            for find in finds:
                db.execute(
                    """INSERT INTO sites (universe_id, host, name, description, style_notes)
                       VALUES (%(u)s, %(host)s, %(site_name)s, %(description)s, %(style_notes)s) ON CONFLICT DO NOTHING""",
                    {**find, "u": universe_id})
                db.execute(
                    """INSERT INTO findings (universe_id, address, title, site_name, words, reached)
                       VALUES (%(u)s, %(address)s, %(title)s, %(site_name)s, %(words)s, true)
                       ON CONFLICT (universe_id, address) DO UPDATE SET title = excluded.title, words = excluded.words,
                           site_name = excluded.site_name, reached = true, meaning = NULL WHERE findings.page_id IS NULL""",
                    {**find, "u": universe_id})
            self._event(db, universe_id, "oracle.reached", {"query": key, "addresses": [find["address"] for find in finds]})

    # People. As everywhere, every query names its universe.

    def site_of(self, page_id: int) -> dict:
        with self.pool.connection() as db:
            return db.execute("SELECT s.* FROM sites s JOIN pages p ON p.site_id = s.id WHERE p.id = %s", (page_id,)).fetchone()

    def posters(self, page_id: int, parts) -> list[str]:
        """Who has written on a page, from the words it was made of. `parts` takes a post apart."""
        with self.pool.connection() as db:
            row = db.execute("""SELECT e.content FROM editions e JOIN pages p ON p.id = e.page_id AND p.edition = e.edition
                                WHERE p.id = %s""", (page_id,)).fetchone()
        blocks = (row and row["content"] or {}).get("blocks", [])
        names = [parts(line)[0].strip(" *@") for block in blocks if block["kind"] == "posts" for line in block["lines"]]
        return list(dict.fromkeys(name for name in names if 2 < len(name) <= 32 and name[0].isalnum()
                                  and (" " not in name or name.istitle())))[:5]

    _PERSON = """SELECT i.*, s.name AS site_name, s.host, s.description AS site_description, s.theme
                 FROM inhabitants i JOIN sites s ON s.id = i.site_id"""

    def inhabitants(self, universe_id: str) -> list[dict]:
        """Everybody met so far, whoever was in touch last first."""
        with self.pool.connection() as db:
            return db.execute(
                f"""SELECT i.*, m.last_at, m.unanswered FROM ({self._PERSON} WHERE i.universe_id = %s) i
                    LEFT JOIN LATERAL (SELECT created_at AS last_at, from_visitor AS unanswered FROM messages
                                       WHERE inhabitant_id = i.id ORDER BY id DESC LIMIT 1) m ON true
                    ORDER BY coalesce(m.last_at, i.created_at) DESC, i.id DESC""", (universe_id,)).fetchall()

    def inhabitant(self, universe_id: str, person_id: int) -> dict | None:
        with self.pool.connection() as db:
            return db.execute(f"{self._PERSON} WHERE i.universe_id = %s AND i.id = %s", (universe_id, person_id)).fetchone()

    def add_inhabitant(self, universe_id: str, site_id: int, person: dict, ties: list[dict]) -> int:
        with self.pool.connection() as db:
            person_id = db.execute(
                """INSERT INTO inhabitants (universe_id, site_id, keeper, name, occupation, medium, persona)
                   VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id""",
                (universe_id, site_id, person["keeper"], person["name"], person["occupation"], person["medium"],
                 Jsonb(person["persona"]))).fetchone()["id"]
            with db.cursor() as cursor:
                cursor.executemany(
                    """INSERT INTO ties (universe_id, inhabitant_id, name, relation, feeling) VALUES (%s, %s, %s, %s, %s)
                       ON CONFLICT DO NOTHING""",
                    [(universe_id, person_id, tie["name"], tie["relation"], tie["feeling"]) for tie in ties])
            self._event(db, universe_id, "inhabitant.met", {"inhabitant": person_id, "name": person["name"]})
            return person_id

    def ties(self, universe_id: str, person_id: int) -> list[dict]:
        with self.pool.connection() as db:
            return db.execute("SELECT name, relation, feeling FROM ties WHERE universe_id = %s AND inhabitant_id = %s ORDER BY name",
                              (universe_id, person_id)).fetchall()

    def ties_to(self, universe_id: str, name: str) -> list[dict]:
        """What people met so far have said of somebody."""
        with self.pool.connection() as db:
            return db.execute(
                """SELECT i.name AS who, t.relation, t.feeling FROM ties t JOIN inhabitants i ON i.id = t.inhabitant_id
                   WHERE t.universe_id = %s AND lower(t.name) = lower(%s) ORDER BY i.id LIMIT 3""", (universe_id, name)).fetchall()

    def unacquainted(self, universe_id: str, person_id: int) -> list[dict]:
        """Facts it has not been decided about whether somebody knows them."""
        with self.pool.connection() as db:
            return db.execute(
                """SELECT f.id, f.subject, f.attribute, f.statement, f.page_id, p.site_id FROM facts f LEFT JOIN pages p ON p.id = f.page_id
                   WHERE f.universe_id = %s AND f.until IS NULL AND NOT EXISTS (SELECT 1 FROM acquaintance a WHERE a.fact_id = f.id AND a.inhabitant_id = %s)
                   ORDER BY f.id""", (universe_id, person_id)).fetchall()

    def acquaint(self, universe_id: str, person_id: int, known: list[tuple[int, str]]) -> None:
        with self.pool.connection() as db, db.cursor() as cursor:
            cursor.executemany("INSERT INTO acquaintance VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING",
                               [(universe_id, person_id, fact_id, how) for fact_id, how in known])

    def acquaintance(self, universe_id: str, person_id: int) -> list[dict]:
        with self.pool.connection() as db:
            return db.execute(
                """SELECT f.id, f.subject, f.attribute, f.value, f.statement, a.how FROM acquaintance a JOIN facts f ON f.id = a.fact_id
                   WHERE a.universe_id = %s AND a.inhabitant_id = %s AND f.until IS NULL ORDER BY f.id""", (universe_id, person_id)).fetchall()

    def own_pages(self, universe_id: str, host: str, about: str, limit: int = 2) -> list[dict]:
        """Opened pages of one site that have any of the words, best first."""
        with self.pool.connection() as db:
            return db.execute(
                """WITH q AS (SELECT replace(plainto_tsquery('english', %(about)s)::text, '&', '|')::tsquery AS query)
                   SELECT p.title, p.html FROM pages p JOIN sites s ON s.id = p.site_id, q,
                          LATERAL (SELECT to_tsvector('english', p.title || ' ' || regexp_replace(p.html, '<[^>]*>', ' ', 'g')) AS words) t
                   WHERE p.universe_id = %(u)s AND s.host = %(host)s AND t.words @@ q.query
                   ORDER BY ts_rank(t.words, q.query, 1) DESC, p.id LIMIT %(n)s""",
                {"u": universe_id, "host": host, "about": about, "n": limit}).fetchall()

    def messages(self, universe_id: str, person_id: int, after: int = 0) -> list[dict]:
        with self.pool.connection() as db:
            return db.execute(
                """SELECT id, from_visitor, text, signed, day, created_at, aside FROM messages
                   WHERE universe_id = %s AND inhabitant_id = %s AND id > %s ORDER BY id""", (universe_id, person_id, after)).fetchall()

    def add_message(self, universe_id: str, person_id: int, from_visitor: bool, text: str, signed: str, aside: dict | None = None) -> dict:
        with self.pool.connection() as db:
            return db.execute(
                """INSERT INTO messages (universe_id, inhabitant_id, from_visitor, text, signed, day, aside)
                   VALUES (%s, %s, %s, %s, %s, coalesce((SELECT day FROM clocks WHERE universe_id = %s), 0), %s)
                   RETURNING id, from_visitor, text, signed, day, created_at, aside""",
                (universe_id, person_id, from_visitor, text, signed, universe_id, aside and Jsonb(aside))).fetchone()

    def memories(self, universe_id: str, person_id: int) -> list[str]:
        with self.pool.connection() as db:
            return [row["text"] for row in db.execute(
                "SELECT text FROM memories WHERE universe_id = %s AND inhabitant_id = %s ORDER BY id DESC LIMIT 60", (universe_id, person_id))]

    def keep_memories(self, universe_id: str, person_id: int, summary: str, up_to: int, lines: list[str]) -> None:
        with self.pool.connection() as db:
            if db.execute("""UPDATE inhabitants SET summary = %s, summarized_to = %s
                             WHERE universe_id = %s AND id = %s AND summarized_to < %s RETURNING 1""",
                          (summary, up_to, universe_id, person_id, up_to)).fetchone():
                self._remember(db, universe_id, person_id, lines)

    @staticmethod
    def _remember(db, universe_id: str, person_id: int, lines: list[str]) -> None:
        with db.cursor() as cursor:
            cursor.executemany("INSERT INTO memories (universe_id, inhabitant_id, text) VALUES (%s, %s, %s)",
                               [(universe_id, person_id, line) for line in lines])

    def learn(self, universe_id: str, person_id: int, visitor: str, lines: list[str]) -> None:
        """What a visitor has just said of themselves, in their own words, and what to call them."""
        with self.pool.connection() as db:
            if visitor:
                db.execute("UPDATE inhabitants SET visitor = %s WHERE universe_id = %s AND id = %s", (visitor, universe_id, person_id))
            self._remember(db, universe_id, person_id, lines)

    # Time

    def clock(self, universe_id: str) -> dict | None:
        with self.pool.connection() as db:
            return db.execute("SELECT * FROM clocks WHERE universe_id = %s", (universe_id,)).fetchone()

    def add_clock(self, universe_id: str, state: dict, running: bool, pace: float, at) -> None:
        with self.pool.connection() as db:
            if db.execute("""INSERT INTO clocks (universe_id, running, pace, anchor_at, state) VALUES (%s, %s, %s, %s, %s)
                             ON CONFLICT DO NOTHING RETURNING 1""", (universe_id, running, pace, at, Jsonb(state))).fetchone():
                self._event(db, universe_id, "time.began", {"running": running, "pace": pace})

    @contextmanager
    def time(self, universe_id: str):
        """The clock of a universe, held by one at a time. Everything done with it is saved together or not at all."""
        with self.pool.connection() as db:
            clock = db.execute("SELECT * FROM clocks WHERE universe_id = %s FOR UPDATE", (universe_id,)).fetchone()
            yield Time(db, universe_id, clock, self._event)

    def seen(self, universe_id: str, day: int) -> None:
        with self.pool.connection() as db:
            db.execute("UPDATE clocks SET seen_day = greatest(seen_day, %s) WHERE universe_id = %s", (day, universe_id))

    _HAPPENING = "seq, day, domain, kind, weight, headline, statement, about, cause, origin, effects, hash"

    def happenings(self, universe_id: str, *, after_day: int = -1, before: int | None = None, domain: str | None = None, least: int = 1,
                   limit: int | None = 100, newest: bool = False) -> list[dict]:
        with self.pool.connection() as db:
            return db.execute(
                f"""SELECT {self._HAPPENING} FROM happenings
                    WHERE universe_id = %s AND day > %s AND (%s::int IS NULL OR seq < %s) AND (%s::text IS NULL OR domain = %s) AND weight >= %s
                    ORDER BY seq {'DESC' if newest else 'ASC'} LIMIT %s""",
                (universe_id, after_day, before, before, domain, domain, least, limit)).fetchall()

    def happenings_by_seq(self, universe_id: str, seqs: list[int]) -> dict[int, dict]:
        with self.pool.connection() as db:
            return {row["seq"]: row for row in db.execute(
                f"SELECT {self._HAPPENING} FROM happenings WHERE universe_id = %s AND seq = ANY(%s)", (universe_id, seqs))}

    def consequences(self, universe_id: str, seqs: list[int]) -> list[dict]:
        with self.pool.connection() as db:
            return db.execute("SELECT seq, cause, headline FROM happenings WHERE universe_id = %s AND cause = ANY(%s) AND weight > 0 ORDER BY seq",
                              (universe_id, seqs)).fetchall()

    def facts_on(self, universe_id: str, day: int) -> list[dict]:
        """What was true on a day, which need not be today."""
        with self.pool.connection() as db:
            return db.execute(
                """SELECT subject, attribute, value, statement, since, until FROM facts
                   WHERE universe_id = %s AND coalesce(since, 0) <= %s AND (until IS NULL OR until > %s) ORDER BY id""",
                (universe_id, day, day)).fetchall()

    def unreported(self, universe_id: str, limit: int) -> list[dict]:
        """Events worth a report that are not in the index yet, with what caused them."""
        with self.pool.connection() as db:
            return db.execute(
                """SELECT h.seq, h.day, h.headline, h.statement, h.about, h.domain, u.year AS began, c.statement AS because FROM happenings h
                   JOIN universes u ON u.id = h.universe_id
                   LEFT JOIN happenings c ON c.universe_id = h.universe_id AND c.seq = h.cause AND c.weight > 0
                   WHERE h.universe_id = %s AND h.weight >= 2
                     AND NOT EXISTS (SELECT 1 FROM findings f WHERE f.universe_id = h.universe_id AND f.happening = h.seq)
                   ORDER BY h.seq DESC LIMIT %s""", (universe_id, limit)).fetchall()

    def report(self, universe_id: str, rows: list[dict]) -> None:
        with self.pool.connection() as db, db.cursor() as cursor:
            cursor.executemany(
                """INSERT INTO findings (universe_id, address, title, site_name, words, reached, happening, meaning)
                   VALUES (%(u)s, %(address)s, %(title)s, %(site_name)s, %(words)s, true, %(seq)s, %(meaning)s::vector) ON CONFLICT DO NOTHING""",
                [{**row, "u": universe_id, "meaning": _vector(row["meaning"])} for row in rows])

    def unwitnessed(self, universe_id: str, person_id: int, until_day: int, limit: int = 80) -> list[dict]:
        """Events it has not been decided about whether they have reached somebody."""
        with self.pool.connection() as db:
            return db.execute(
                f"""SELECT {self._HAPPENING} FROM happenings h WHERE universe_id = %s AND weight > 0 AND day <= %s
                      AND NOT EXISTS (SELECT 1 FROM witnessed w WHERE w.inhabitant_id = %s AND w.seq = h.seq)
                    ORDER BY seq DESC LIMIT %s""", (universe_id, until_day, person_id, limit)).fetchall()

    def witness(self, universe_id: str, person_id: int, heard: list[tuple[int, str]]) -> None:
        with self.pool.connection() as db, db.cursor() as cursor:
            cursor.executemany("INSERT INTO witnessed VALUES (%s, %s, %s, %s) ON CONFLICT DO NOTHING",
                               [(universe_id, person_id, seq, how) for seq, how in heard])

    def witnessed(self, universe_id: str, person_id: int, limit: int = 80) -> list[dict]:
        with self.pool.connection() as db:
            return db.execute(
                """SELECT h.seq, h.day, h.weight, h.statement, h.about, w.how FROM witnessed w
                   JOIN happenings h ON h.universe_id = w.universe_id AND h.seq = w.seq
                   WHERE w.universe_id = %s AND w.inhabitant_id = %s AND w.how <> 'unknown' ORDER BY h.seq DESC LIMIT %s""",
                (universe_id, person_id, limit)).fetchall()

    # Spending

    def record_call(self, purpose: str, model: str, input_tokens: int, output_tokens: int, cost: Decimal,
                    seconds: float | None = None) -> None:
        with self.pool.connection() as db:
            db.execute(
                """INSERT INTO model_calls (purpose, model, input_tokens, output_tokens, cost_usd, seconds)
                   VALUES (%s, %s, %s, %s, %s, %s)""", (purpose, model, input_tokens, output_tokens, cost, seconds))

    def spent_today(self) -> Decimal:
        with self.pool.connection() as db:
            return db.execute(
                """SELECT coalesce(sum(cost_usd), 0) AS spent FROM model_calls
                   WHERE created_at >= date_trunc('day', now() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'"""
            ).fetchone()["spent"]


class Time:
    """What may be done while holding a universe's clock."""

    def __init__(self, db: psycopg.Connection, universe_id: str, clock: dict, log):
        self.db, self.universe_id, self.clock, self.log = db, universe_id, clock, log

    def happen(self, events: list[dict], changes: list[tuple]) -> None:
        """Adds events to history, and ends and adds the facts they concern. No fact is ever overwritten."""
        with self.db.cursor() as cursor:
            cursor.executemany(
                """INSERT INTO happenings (universe_id, seq, day, domain, kind, weight, headline, statement, about, cause, origin, effects, hash)
                   VALUES (%(u)s, %(seq)s, %(day)s, %(domain)s, %(kind)s, %(weight)s, %(headline)s, %(statement)s, %(about)s, %(cause)s,
                           %(origin)s, %(effects)s, %(hash)s)""",
                [{**event, "u": self.universe_id, "effects": Jsonb(event["effects"])} for event in events])
        with self.db.pipeline():  # hundreds of small changes, and one trip to the database
            self._change(changes)

    def _change(self, changes: list[tuple]) -> None:
        for what, seq, day, *rest in changes:
            if what == "add":
                self.db.execute(
                    """INSERT INTO facts (universe_id, subject, attribute, value, statement, since, made_by)
                       VALUES (%s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING""", (self.universe_id, *rest, day, seq))
                continue
            where, values = {
                "end": ("lower(subject) = lower(%s) AND lower(attribute) = ANY(SELECT lower(a) FROM unnest(%s::text[]) a)", rest),
                "vacate": ("lower(attribute) = 'office' AND value = %s", rest), "repeal": ("attribute = %s", rest),
                # What pages have said in their own words about something that is no longer so.
                "restated": ("page_id IS NOT NULL AND value = %s AND search @@ plainto_tsquery('english', %s)", rest)}[what]
            self.db.execute(f"UPDATE facts SET until = %s, ended_by = %s WHERE universe_id = %s AND until IS NULL AND {where}",
                            (day, seq, self.universe_id, *values))

    def save(self, state: dict, day: int, let_go=None) -> None:
        """`let_go` is the time from which the clock starts afresh at `day`."""
        self.db.execute("UPDATE clocks SET state = %s, day = %s WHERE universe_id = %s", (Jsonb(state), day, self.universe_id))
        if let_go:
            self.db.execute("UPDATE clocks SET anchor_day = %s, anchor_at = %s WHERE universe_id = %s", (day, let_go, self.universe_id))

    def wind(self, exact: float, at, running: bool, pace: float) -> None:
        self.db.execute("UPDATE clocks SET anchor_day = %s, anchor_at = %s, running = %s, pace = %s WHERE universe_id = %s",
                        (exact, at, running, pace, self.universe_id))
        self.log(self.db, self.universe_id, "time.set", {"day": exact, "running": running, "pace": pace})
