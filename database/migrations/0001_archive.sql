CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE universes (
    id            text PRIMARY KEY CHECK (id ~ '^U-[0-9]{5}$'),
    name          text NOT NULL,
    tagline       text NOT NULL,
    year          integer NOT NULL,
    seed          bigint NOT NULL,
    stability     real NOT NULL,
    entry_address text NOT NULL,
    -- Laws, institutions, people, history and style guide, as authored.
    genesis       jsonb NOT NULL,
    hidden        boolean NOT NULL DEFAULT false,
    created_at    timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE sites (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    universe_id text NOT NULL REFERENCES universes(id),
    host        text NOT NULL,
    name        text NOT NULL,
    description text NOT NULL,
    style_notes text NOT NULL DEFAULT '',
    UNIQUE (universe_id, host)
);

CREATE TABLE pages (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    universe_id text NOT NULL REFERENCES universes(id),
    site_id     bigint NOT NULL REFERENCES sites(id),
    address     text NOT NULL,
    title       text NOT NULL,
    css         text NOT NULL,
    html        text NOT NULL,
    model       text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (universe_id, address)
);

CREATE TABLE links (
    page_id        bigint NOT NULL REFERENCES pages(id),
    target_address text NOT NULL,
    label          text NOT NULL,
    PRIMARY KEY (page_id, target_address)
);
CREATE INDEX links_target ON links (target_address);

CREATE TABLE facts (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    universe_id text NOT NULL REFERENCES universes(id),
    subject     text NOT NULL,
    attribute   text NOT NULL,
    value       text NOT NULL,
    statement   text NOT NULL,
    -- NULL means the fact is part of the founding canon.
    page_id     bigint REFERENCES pages(id),
    created_at  timestamptz NOT NULL DEFAULT now(),
    search      tsvector GENERATED ALWAYS AS (
                    to_tsvector('english', subject || ' ' || statement)) STORED
);
CREATE UNIQUE INDEX facts_one_value ON facts (universe_id, lower(subject), lower(attribute));
CREATE INDEX facts_search ON facts USING gin (search);

CREATE TABLE visits (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    universe_id text NOT NULL REFERENCES universes(id),
    page_id     bigint NOT NULL REFERENCES pages(id),
    visited_at  timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX visits_recent ON visits (universe_id, visited_at DESC);

CREATE TABLE events (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    universe_id text NOT NULL REFERENCES universes(id),
    type        text NOT NULL,
    payload     jsonb NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now()
);

CREATE FUNCTION events_are_append_only() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
    RAISE EXCEPTION 'events is append-only';
END $$;
CREATE TRIGGER events_append_only BEFORE UPDATE OR DELETE ON events
    FOR EACH ROW EXECUTE FUNCTION events_are_append_only();

-- One row per model call, including calls whose output was thrown away.
CREATE TABLE model_calls (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    purpose       text NOT NULL,
    model         text NOT NULL,
    input_tokens  integer NOT NULL,
    output_tokens integer NOT NULL,
    cost_usd      numeric(12, 6) NOT NULL,
    created_at    timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX model_calls_day ON model_calls (created_at);
