"""The part of ARCHIVE that lies between universes. Nothing else reads or writes these tables."""
import secrets
from contextlib import contextmanager

import psycopg
from psycopg.types.json import Jsonb

from services.archive import Archive

OPEN = """(SELECT count(*) FROM conclusions d WHERE d.mystery = c.mystery) >= c.after
          AND NOT EXISTS (SELECT 1 FROM unnest(c.needs) AS need WHERE NOT EXISTS (
              SELECT 1 FROM clues o WHERE o.mystery = c.mystery AND o.n = need AND o.found_at IS NOT NULL))"""


class Between:
    def __init__(self, archive: Archive, seed: int | None = None):
        self.archive, self._seed = archive, seed

    @property
    def pool(self):
        return self.archive.pool

    def rows(self, sql: str, *values) -> list[dict]:
        with self.pool.connection() as db:
            return db.execute(sql, values).fetchall()

    def seed(self) -> int:
        """Chosen once, when anything is first asked about the multiverse."""
        found = self.rows("SELECT seed FROM multiverse")
        if not found:
            self.rows("INSERT INTO multiverse (seed) VALUES (%s) ON CONFLICT DO NOTHING RETURNING seed",
                      secrets.randbits(62) if self._seed is None else self._seed)
            found = self.rows("SELECT seed FROM multiverse")
        return found[0]["seed"]

    @contextmanager
    def joining(self):
        """One universe joins at a time, with everything that follows from it, or not at all."""
        self.seed()
        with self.pool.connection() as db:
            db.execute("SELECT 1 FROM multiverse FOR UPDATE")
            yield Joining(db)

    # Reading

    def nodes(self) -> list[dict]:
        return self.rows("SELECT n.universe_id AS id, n.joined, n.seed, n.thin, n.face, n.out_of FROM nodes n ORDER BY n.joined")

    def is_open(self, universe_id: str) -> bool:
        return bool(self.rows("SELECT 1 AS x FROM nodes WHERE universe_id = %s", universe_id))

    def mysteries(self) -> list[dict]:
        return self.rows("SELECT * FROM mysteries ORDER BY number")

    def mystery(self, number: int) -> dict | None:
        return next(iter(self.rows("SELECT * FROM mysteries WHERE number = %s", number)), None)

    def begun(self) -> list[dict]:
        """Mysteries somebody has found something of, latest find first."""
        return self.rows("""SELECT m.*, (SELECT count(*) FROM conclusions d WHERE d.mystery = m.number) AS drawn FROM mysteries m
                            JOIN LATERAL (SELECT max(found_at) AS last FROM clues c WHERE c.mystery = m.number) f ON f.last IS NOT NULL
                            ORDER BY f.last DESC""")

    def drawn(self, number: int) -> int:
        return self.rows("SELECT count(*) AS n FROM conclusions WHERE mystery = %s", number)[0]["n"]

    def hidden_at(self, universe_id: str) -> dict | None:
        return next(iter(self.rows("SELECT * FROM mysteries WHERE hidden = %s", universe_id)), None)

    def connections(self, found: bool | None = None) -> list[dict]:
        return self.rows("SELECT * FROM connections WHERE %s::boolean IS NULL OR (found_at IS NOT NULL) = %s ORDER BY id", found, found)

    def touching(self) -> list[tuple[str, str]]:
        return [(row["a"], row["b"]) for row in self.rows("SELECT a, b FROM connections WHERE kind = 'touch' ORDER BY id")]

    def doubles_of(self, universe_id: str, name: str) -> list[dict]:
        """Who somebody turned out to be elsewhere, if a visitor has found out."""
        return self.rows("""SELECT detail FROM connections WHERE kind = 'double' AND found_at IS NOT NULL
                            AND (a = %s AND detail ->> 'in_a' = %s OR b = %s AND detail ->> 'in_b' = %s)""", universe_id, name, universe_id, name)

    def found(self, number: int) -> list[dict]:
        return self.rows("SELECT n, universe_id, channel, host, found_at, found_on FROM clues WHERE mystery = %s AND found_at IS NOT NULL ORDER BY found_at, n", number)

    def within_reach(self, universe_id: str | None = None, channel: str | None = None) -> list[dict]:
        """Clues that could be found now: nothing they need is missing. Those found already are not among them."""
        return self.rows(f"""SELECT c.*, m.structure -> 'clues' -> c.n AS clue FROM clues c JOIN mysteries m ON m.number = c.mystery
                             WHERE c.found_at IS NULL AND (%s::text IS NULL OR c.universe_id = %s) AND (%s::text IS NULL OR c.channel = %s) AND {OPEN}
                             ORDER BY c.mystery, c.n""", universe_id, universe_id, channel, channel)

    def on_page(self, universe_id: str, host: str) -> list[dict]:
        """What is, or was, to be seen on the front page of a site. Letters are among them, for those who
        answered there may be dead."""
        return self.rows(f"""SELECT c.*, m.structure -> 'clues' -> c.n AS clue FROM clues c JOIN mysteries m ON m.number = c.mystery
                             WHERE c.universe_id = %s AND c.host = %s AND c.channel IN ('page', 'letter') AND (c.found_at IS NOT NULL OR {OPEN})
                             ORDER BY c.mystery, c.n""", universe_id, host)

    # Writing

    def keep(self, number: int, n: int, day: int | None) -> bool:
        """Whether it could be found, and had not been."""
        return bool(self.rows(f"""UPDATE clues c SET found_at = clock_timestamp(), found_on = %s
                                  WHERE c.mystery = %s AND c.n = %s AND c.found_at IS NULL AND {OPEN} RETURNING 1 AS x""", day, number, n))

    def conclude(self, number: int, stage: int) -> None:
        self.rows("INSERT INTO conclusions (mystery, stage) VALUES (%s, %s) ON CONFLICT DO NOTHING RETURNING 1 AS x", number, stage)

    def reveal(self, pairs: list[tuple[str, str]], kinds: list[str], mystery: int | None = None) -> None:
        for a, b in pairs:
            self.rows("""UPDATE connections SET found_at = now() WHERE a = %s AND b = %s AND kind = ANY(%s) AND found_at IS NULL
                         AND (%s::int IS NULL OR mystery = %s) RETURNING 1 AS x""", a, b, kinds, mystery, mystery)

    def add_parallel(self, a: str, b: str, key: str, detail: dict) -> None:
        self.rows("""INSERT INTO connections (a, b, kind, key, detail, found_at) VALUES (%s, %s, 'parallel', %s, %s, now())
                     ON CONFLICT DO NOTHING RETURNING 1 AS x""", a, b, key, Jsonb(detail))

    def dress(self, number: int, dressing: dict) -> None:
        self.rows("UPDATE mysteries SET dressing = %s WHERE number = %s AND dressing IS NULL RETURNING 1 AS x", Jsonb(dressing), number)

    def opened(self, number: int) -> None:
        self.rows("UPDATE mysteries SET opened_at = now() WHERE number = %s AND opened_at IS NULL RETURNING 1 AS x", number)

    def notes(self, text: str | None = None) -> str:
        self.seed()
        if text is not None:
            self.rows("UPDATE multiverse SET notes = %s RETURNING 1 AS x", text)
        return self.rows("SELECT notes FROM multiverse")[0]["notes"]


class Joining:
    """What may be done while a universe joins."""

    def __init__(self, db: psycopg.Connection):
        self.db = db

    def nodes(self) -> list[dict]:
        return self.db.execute("SELECT universe_id AS id, joined, seed, thin, face, out_of FROM nodes ORDER BY joined").fetchall()

    def lean(self) -> list[dict]:
        """Without their faces, of which there may be thousands."""
        return self.db.execute("SELECT universe_id AS id, joined, seed, thin FROM nodes ORDER BY joined").fetchall()

    def faces(self, ids: list[str]) -> dict[str, dict]:
        return {row["universe_id"]: row["face"] for row in self.db.execute("SELECT universe_id, face FROM nodes WHERE universe_id = ANY(%s)", (ids,))}

    def neighbours(self, universe_id: str) -> list[str]:
        return [row["id"] for row in self.db.execute(
            """SELECT b AS id FROM connections WHERE a = %(u)s AND kind = 'touch' UNION SELECT a FROM connections WHERE b = %(u)s AND kind = 'touch' ORDER BY id""",
            {"u": universe_id})]

    def count(self) -> int:
        return self.db.execute("SELECT coalesce(max(number), 0) AS n FROM mysteries").fetchone()["n"]

    def is_hidden(self, place: str) -> bool:
        return bool(self.db.execute("SELECT 1 FROM mysteries WHERE hidden = %s UNION SELECT 1 FROM nodes WHERE universe_id = %s", (place, place)).fetchone())

    def is_lived_in(self, place: str) -> bool:
        return bool(self.db.execute("SELECT 1 FROM universes WHERE id = %s UNION SELECT 1 FROM signals WHERE universe_id = %s AND state = 'seeking'", (place, place)).fetchone())

    def add_node(self, node: dict) -> None:
        self.db.execute("INSERT INTO nodes (universe_id, joined, seed, thin, face, out_of) VALUES (%s, %s, %s, %s, %s, %s)",
                        (node["id"], node["joined"], node["seed"], node["thin"], Jsonb(node["face"]), node["out_of"]))

    def connect(self, a: str, b: str, kind: str, key: str = "", detail: dict | None = None, mystery: int | None = None, found: bool = False) -> None:
        self.db.execute("""INSERT INTO connections (a, b, kind, key, detail, mystery, found_at) VALUES (%s, %s, %s, %s, %s, %s, CASE WHEN %s THEN now() END)
                           ON CONFLICT DO NOTHING""", (a, b, kind, key, Jsonb(detail or {}), mystery, found))

    def add_mystery(self, made: dict, wish: str, avoided: list[str]) -> None:
        self.db.execute("INSERT INTO mysteries (number, structure, worlds, hidden, wish, avoided) VALUES (%s, %s, %s, %s, %s, %s)",
                        (made["number"], Jsonb(made), made["worlds"], made["hidden"], wish, avoided))
        with self.db.cursor() as cursor:
            cursor.executemany("INSERT INTO clues (mystery, n, universe_id, channel, host, keyword, needs, after) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)",
                               [(made["number"], c["n"], c["universe"], c["channel"], c["host"], c["keyword"], c["needs"], c["after"]) for c in made["clues"]])
