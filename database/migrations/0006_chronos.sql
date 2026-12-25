-- Time. Without a row here a universe stands still, as the ones made before CHRONOS do.
CREATE TABLE clocks (
    universe_id text PRIMARY KEY REFERENCES universes(id),
    -- World days since the universe was found, simulated and saved up to this one.
    day         integer NOT NULL DEFAULT 0 CHECK (day >= 0),
    running     boolean NOT NULL,
    -- World days in one real day.
    pace        real NOT NULL CHECK (pace >= 0 AND pace <= 365),
    -- It was world day `anchor_day` at `anchor_at`.
    anchor_day  double precision NOT NULL DEFAULT 0,
    anchor_at   timestamptz NOT NULL DEFAULT now(),
    -- The last day a visitor was here.
    seen_day    integer NOT NULL DEFAULT 0,
    -- Where the simulation stands: a sum of `happenings`, and the queue of what is due. It can be worked out again.
    state       jsonb NOT NULL
);

-- Everything that ever happened. The only thing that changes the state of a universe.
CREATE TABLE happenings (
    universe_id text NOT NULL REFERENCES universes(id),
    seq         integer NOT NULL CHECK (seq > 0),
    day         integer NOT NULL,
    domain      text NOT NULL CHECK (domain IN ('economy', 'politics', 'culture', 'technology', 'environment', 'ledger')),
    kind        text NOT NULL,
    -- 0 is bookkeeping nobody notices, 3 is what everybody talks about.
    weight      smallint NOT NULL CHECK (weight BETWEEN 0 AND 3),
    headline    text NOT NULL,
    statement   text NOT NULL,
    about       text[] NOT NULL,
    cause       integer CHECK (cause < seq),
    -- `seed`: follows from the seed. `model`: imagined once, and from then on an input like the seed.
    origin      text NOT NULL CHECK (origin IN ('seed', 'model')),
    effects     jsonb NOT NULL,
    -- Of this event and the hash before it, so that no part of history can be changed unnoticed.
    hash        text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (universe_id, seq),
    FOREIGN KEY (universe_id, cause) REFERENCES happenings (universe_id, seq)
);
CREATE INDEX happenings_by_day ON happenings (universe_id, day);

CREATE FUNCTION history_is_kept() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'history is append-only';
END $$;
CREATE TRIGGER happenings_kept BEFORE UPDATE OR DELETE ON happenings FOR EACH ROW EXECUTE FUNCTION history_is_kept();

CREATE FUNCTION history_goes_forward() RETURNS trigger LANGUAGE plpgsql AS $$
DECLARE before record;
BEGIN
    SELECT seq, day INTO before FROM happenings WHERE universe_id = NEW.universe_id ORDER BY seq DESC LIMIT 1;
    IF NEW.seq <> coalesce(before.seq, 0) + 1 OR NEW.day < coalesce(before.day, 0) THEN
        RAISE EXCEPTION 'history goes forward, one event at a time';
    END IF;
    RETURN NEW;
END $$;
CREATE TRIGGER happenings_forward BEFORE INSERT ON happenings FOR EACH ROW EXECUTE FUNCTION history_goes_forward();

-- Facts hold for a time. NULL `since` is from before anybody looked, NULL `until` is still true.
ALTER TABLE facts ADD COLUMN since integer, ADD COLUMN until integer,
    ADD COLUMN made_by integer, ADD COLUMN ended_by integer,
    ADD CONSTRAINT facts_made_by FOREIGN KEY (universe_id, made_by) REFERENCES happenings (universe_id, seq),
    ADD CONSTRAINT facts_ended_by FOREIGN KEY (universe_id, ended_by) REFERENCES happenings (universe_id, seq),
    ADD CONSTRAINT facts_in_order CHECK (until IS NULL OR since IS NULL OR until >= since);
DROP INDEX facts_one_value;
CREATE UNIQUE INDEX facts_one_value ON facts (universe_id, lower(subject), lower(attribute)) WHERE until IS NULL;

-- A fact can end, once, because of an event. Nothing else about it can change, and none is ever removed.
CREATE FUNCTION facts_are_kept() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    IF TG_OP = 'UPDATE' AND OLD.until IS NULL AND NEW.until IS NOT NULL AND NEW.ended_by IS NOT NULL
       AND (NEW.id, NEW.universe_id, NEW.subject, NEW.attribute, NEW.value, NEW.statement, NEW.page_id, NEW.since, NEW.made_by)
           IS NOT DISTINCT FROM
           (OLD.id, OLD.universe_id, OLD.subject, OLD.attribute, OLD.value, OLD.statement, OLD.page_id, OLD.since, OLD.made_by) THEN
        RETURN NEW;
    END IF;
    RAISE EXCEPTION 'facts are kept: end this one and add another';
END $$;
CREATE TRIGGER facts_kept BEFORE UPDATE OR DELETE ON facts FOR EACH ROW EXECUTE FUNCTION facts_are_kept();

-- The world day something was written.
ALTER TABLE editions ADD COLUMN day integer NOT NULL DEFAULT 0;
ALTER TABLE messages ADD COLUMN day integer NOT NULL DEFAULT 0;

-- A finding that is a report of an event nobody has read yet.
ALTER TABLE findings ADD COLUMN happening integer,
    ADD CONSTRAINT findings_happening FOREIGN KEY (universe_id, happening) REFERENCES happenings (universe_id, seq);
CREATE UNIQUE INDEX findings_one_report ON findings (universe_id, happening) WHERE happening IS NOT NULL;

-- Which events have reached somebody, decided once.
CREATE TABLE witnessed (
    universe_id   text NOT NULL,
    inhabitant_id bigint NOT NULL,
    seq           integer NOT NULL,
    how           text NOT NULL CHECK (how IN ('sure', 'heard', 'unknown')),
    PRIMARY KEY (inhabitant_id, seq),
    FOREIGN KEY (universe_id, inhabitant_id) REFERENCES inhabitants (universe_id, id),
    FOREIGN KEY (universe_id, seq) REFERENCES happenings (universe_id, seq)
);
