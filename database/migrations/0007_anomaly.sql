-- What lies between universes. Everything that concerns more than one of them is in these tables and nowhere
-- else: no page, fact, person or search of a universe is ever changed by it.
CREATE TABLE multiverse (
    only_one boolean PRIMARY KEY DEFAULT true CHECK (only_one),
    seed     bigint NOT NULL,
    notes    text NOT NULL DEFAULT ''
);

-- Universes that can be reached from others. Those without a row are sealed.
CREATE TABLE nodes (
    universe_id text PRIMARY KEY REFERENCES universes(id),
    -- Universes join one after another, and the order decides what they touch.
    joined      integer NOT NULL UNIQUE CHECK (joined > 0),
    seed        bigint NOT NULL,
    thin        boolean NOT NULL,
    -- What it looked like from outside when it joined: names, addresses and laws, as mysteries are made of them.
    face        jsonb NOT NULL,
    -- If it was hidden: the mystery that led there.
    out_of      integer,
    joined_at   timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE mysteries (
    number     integer PRIMARY KEY CHECK (number > 0),
    -- The solution, the constraints and where each is found. Settled and proven before anybody hears of it.
    structure  jsonb NOT NULL,
    worlds     text[] NOT NULL,
    hidden     text NOT NULL UNIQUE CHECK (hidden ~ '^U-[0-9]{5}$'),
    wish       text NOT NULL,
    -- Places it could not hide because somebody lived there already.
    avoided    text[] NOT NULL DEFAULT '{}',
    -- How it is told, once the model has been asked. It has no part in the solution.
    dressing   jsonb,
    opened_at  timestamptz,
    created_at timestamptz NOT NULL DEFAULT now()
);
ALTER TABLE nodes ADD CONSTRAINT nodes_out_of FOREIGN KEY (out_of) REFERENCES mysteries (number);

CREATE TABLE connections (
    id       bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    a        text NOT NULL REFERENCES nodes (universe_id),
    b        text NOT NULL REFERENCES nodes (universe_id),
    -- touch: they lie side by side. double: somebody is in both. artifact: something was in both.
    -- parallel: the same thing happened in both. origin: one was found by way of the other.
    kind     text NOT NULL CHECK (kind IN ('touch', 'double', 'artifact', 'parallel', 'origin')),
    -- Tells apart two of the same kind.
    key      text NOT NULL DEFAULT '',
    detail   jsonb NOT NULL DEFAULT '{}',
    mystery  integer REFERENCES mysteries (number),
    -- When a visitor learned of it. Until then it is not on any map.
    found_at timestamptz,
    CHECK (a < b),
    UNIQUE (a, b, kind, key)
);
CREATE INDEX connections_b ON connections (b);

CREATE TABLE clues (
    mystery     integer NOT NULL REFERENCES mysteries (number),
    n           integer NOT NULL,
    universe_id text NOT NULL REFERENCES nodes (universe_id),
    channel     text NOT NULL CHECK (channel IN ('page', 'letter', 'search', 'signal')),
    host        text,
    keyword     text,
    needs       integer[] NOT NULL,
    after       integer NOT NULL,
    found_at    timestamptz,
    -- The day it was in that universe, if time passes there.
    found_on    integer,
    PRIMARY KEY (mystery, n),
    FOREIGN KEY (universe_id, host) REFERENCES sites (universe_id, host)
);
CREATE INDEX clues_here ON clues (universe_id, channel) WHERE found_at IS NULL;

CREATE TABLE conclusions (
    mystery  integer NOT NULL REFERENCES mysteries (number),
    stage    integer NOT NULL,
    drawn_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (mystery, stage)
);

-- What came with an answer and was not written by whoever answered.
ALTER TABLE messages ADD COLUMN aside jsonb;

-- What has been settled stays settled. Only finding something, telling it and opening a place leave a mark.
CREATE FUNCTION between_is_kept() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'UPDATE' AND (to_jsonb(NEW) - '{found_at,found_on,dressing,opened_at}'::text[]) = (to_jsonb(OLD) - '{found_at,found_on,dressing,opened_at}'::text[])
       AND (to_jsonb(OLD) ->> 'found_at' IS NULL OR to_jsonb(NEW) ->> 'found_at' = to_jsonb(OLD) ->> 'found_at')
       AND (to_jsonb(OLD) ->> 'opened_at' IS NULL OR to_jsonb(NEW) ->> 'opened_at' = to_jsonb(OLD) ->> 'opened_at') THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'what lies between universes is settled';
END $$;
CREATE TRIGGER nodes_kept BEFORE UPDATE OR DELETE ON nodes FOR EACH ROW EXECUTE FUNCTION between_is_kept();
CREATE TRIGGER mysteries_kept BEFORE UPDATE OR DELETE ON mysteries FOR EACH ROW EXECUTE FUNCTION between_is_kept();
CREATE TRIGGER connections_kept BEFORE UPDATE OR DELETE ON connections FOR EACH ROW EXECUTE FUNCTION between_is_kept();
CREATE TRIGGER clues_kept BEFORE UPDATE OR DELETE ON clues FOR EACH ROW EXECUTE FUNCTION between_is_kept();
CREATE TRIGGER conclusions_kept BEFORE UPDATE OR DELETE ON conclusions FOR EACH ROW EXECUTE FUNCTION between_is_kept();
