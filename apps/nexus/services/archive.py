"""ARCHIVE: the database. Saved pages are the truth; nothing regenerates them."""
from contextlib import contextmanager
from decimal import Decimal

import psycopg
import yaml
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from models.drafts import Claim
from services.settings import ROOT


class Archive:
    def __init__(self, url: str):
        self.url = url
        # The check replaces connections that died with a restarted database.
        self.pool = ConnectionPool(url, kwargs={"row_factory": dict_row}, open=False, max_size=10,
                                   check=ConnectionPool.check_connection)

    def open(self) -> None:
        self.pool.open(wait=True, timeout=15)
        self.migrate()
        self.load_handcrafted()

    def close(self) -> None:
        self.pool.close()

    # Setup

    def migrate(self) -> None:
        with self.pool.connection() as db:
            db.execute("SELECT pg_advisory_xact_lock(727)")
            db.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY)")
            done = {row["name"] for row in db.execute("SELECT name FROM schema_migrations")}
            for path in sorted((ROOT / "database" / "migrations").glob("*.sql")):
                if path.name not in done:
                    db.execute(path.read_text(encoding="utf-8"))
                    db.execute("INSERT INTO schema_migrations VALUES (%s)", (path.name,))

    def load_handcrafted(self) -> None:
        """Adds authored universes once. An existing universe is never rewritten."""
        for path in sorted((ROOT / "universes" / "handcrafted").glob("*.yaml")):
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

    def universe_names(self) -> list[str]:
        with self.pool.connection() as db:
            return [row["name"] for row in db.execute("SELECT name FROM universes")]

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
                """SELECT p.*, s.name AS site_name, s.theme AS site_theme FROM pages p JOIN sites s ON s.id = p.site_id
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
                   WHERE universe_id = %s AND page_id IS NULL ORDER BY id""", (universe_id,)).fetchall()

    def discovered_facts(self, universe_id: str, about: str, host: str, limit: int = 40) -> list[dict]:
        """Facts from earlier pages: best text matches first, then this site's, then newest."""
        with self.pool.connection() as db:
            return db.execute(
                """WITH q AS (SELECT replace(plainto_tsquery('english', %(about)s)::text, '&', '|')::tsquery AS query)
                   SELECT f.subject, f.attribute, f.value, f.statement
                   FROM facts f JOIN pages p ON p.id = f.page_id JOIN sites s ON s.id = p.site_id, q
                   WHERE f.universe_id = %(universe)s
                   ORDER BY ts_rank(f.search, q.query) DESC, (s.host = %(host)s) DESC, f.id DESC
                   LIMIT %(limit)s""",
                {"about": about, "universe": universe_id, "host": host, "limit": limit}).fetchall()

    def facts_with_keys(self, universe_id: str, claims: list[Claim]) -> dict[tuple[str, str], dict]:
        with self.pool.connection() as db:
            rows = db.execute(
                """SELECT f.subject, f.attribute, f.value, f.statement FROM facts f
                   JOIN unnest(%s::text[], %s::text[]) AS c(subject, attribute)
                     ON lower(f.subject) = lower(c.subject) AND lower(f.attribute) = lower(c.attribute)
                   WHERE f.universe_id = %s""",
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
            """INSERT INTO editions (page_id, edition, title, css, html, content, links, model)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            (page_id, number, title, css, html, Jsonb(content) if content else None, Jsonb(links), model))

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
                """INSERT INTO facts (universe_id, subject, attribute, value, statement, page_id)
                   VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING""",
                [(universe_id, c.subject, c.attribute, c.value, c.statement, page_id) for c in claims])

    # Editions

    def editions(self, page_id: int) -> list[dict]:
        with self.pool.connection() as db:
            return db.execute(
                "SELECT edition, title, created_at FROM editions WHERE page_id = %s ORDER BY edition DESC",
                (page_id,)).fetchall()

    def facts_from(self, page_id: int) -> list[dict]:
        with self.pool.connection() as db:
            return db.execute("SELECT subject, attribute, value, statement FROM facts WHERE page_id = %s ORDER BY id",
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
