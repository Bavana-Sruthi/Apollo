-- People. Somebody exists from the moment a visitor first writes to them, and stays who they are.
ALTER TABLE facts ADD CONSTRAINT facts_in_universe UNIQUE (universe_id, id);

CREATE TABLE inhabitants (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    universe_id   text NOT NULL REFERENCES universes(id),
    -- Where they were found. `keeper` if it is theirs to answer for.
    site_id       bigint NOT NULL,
    keeper        boolean NOT NULL,
    name          text NOT NULL,
    occupation    text NOT NULL,
    medium        text NOT NULL CHECK (medium IN ('letter', 'message', 'portal')),
    -- Temper, manner, wishes, opinions, and what they are ignorant of.
    persona       jsonb NOT NULL,
    -- What they remember of the older part of the correspondence, up to and including a message.
    summary       text NOT NULL DEFAULT '',
    -- What they call the visitor, once they have been told.
    visitor       text NOT NULL DEFAULT '',
    summarized_to bigint NOT NULL DEFAULT 0,
    created_at    timestamptz NOT NULL DEFAULT now(),
    UNIQUE (universe_id, id),
    FOREIGN KEY (universe_id, site_id) REFERENCES sites (universe_id, id)
);
CREATE UNIQUE INDEX inhabitants_one_name ON inhabitants (universe_id, lower(name));

CREATE TABLE ties (
    universe_id   text NOT NULL,
    inhabitant_id bigint NOT NULL,
    -- By name, as the other may not have been met yet.
    name          text NOT NULL,
    relation      text NOT NULL,
    feeling       text NOT NULL,
    PRIMARY KEY (inhabitant_id, name),
    FOREIGN KEY (universe_id, inhabitant_id) REFERENCES inhabitants (universe_id, id)
);

-- What somebody knows of canon. A fact with no row here is one they know nothing about.
CREATE TABLE acquaintance (
    universe_id   text NOT NULL,
    inhabitant_id bigint NOT NULL,
    fact_id       bigint NOT NULL,
    how           text NOT NULL CHECK (how IN ('sure', 'heard', 'unknown')),
    PRIMARY KEY (inhabitant_id, fact_id),
    FOREIGN KEY (universe_id, inhabitant_id) REFERENCES inhabitants (universe_id, id),
    FOREIGN KEY (universe_id, fact_id) REFERENCES facts (universe_id, id)
);

-- What was written, by either side. Nothing here is canon, and nothing reads it but the two of them.
CREATE TABLE messages (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    universe_id   text NOT NULL,
    inhabitant_id bigint NOT NULL,
    from_visitor  boolean NOT NULL,
    text          text NOT NULL,
    signed        text NOT NULL DEFAULT '',
    created_at    timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (universe_id, inhabitant_id) REFERENCES inhabitants (universe_id, id)
);
CREATE INDEX messages_between ON messages (inhabitant_id, id);

-- What the visitor said about themselves, and what was promised. The summary has the rest.
CREATE TABLE memories (
    id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    universe_id   text NOT NULL,
    inhabitant_id bigint NOT NULL,
    text          text NOT NULL,
    created_at    timestamptz NOT NULL DEFAULT now(),
    FOREIGN KEY (universe_id, inhabitant_id) REFERENCES inhabitants (universe_id, id)
);
CREATE INDEX memories_of ON memories (inhabitant_id);
