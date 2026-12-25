-- What ORACLE has heard of: every page somebody opened, and every address that is only known from
-- a link, from a site nobody has visited, or because ORACLE itself came across it. It is an index.
-- Rows for pages are made from `pages` and can be made again.
CREATE TABLE findings (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    universe_id text NOT NULL REFERENCES universes(id),
    address     text NOT NULL,
    -- NULL until somebody opens it.
    page_id     bigint,
    edition     integer,
    title       text NOT NULL,
    site_name   text NOT NULL,
    words       text NOT NULL,
    -- ORACLE came across this one, and WEAVER keeps to what it said about it.
    reached     boolean NOT NULL DEFAULT false,
    search      tsvector GENERATED ALWAYS AS (
                    setweight(to_tsvector('english', title), 'A') ||
                    setweight(to_tsvector('english', site_name || ' ' || translate(address, './-_', '    ')), 'B') ||
                    setweight(to_tsvector('english', words), 'D')) STORED,
    -- NULL if the word vectors were not installed when it was indexed.
    meaning     vector(256),
    created_at  timestamptz NOT NULL DEFAULT now(),
    UNIQUE (universe_id, address),
    FOREIGN KEY (universe_id, page_id) REFERENCES pages (universe_id, id)
);
-- A universe has hundreds of these, not millions, so meanings are compared one by one. An
-- approximate index over all universes would find other universes' rows first and lose ours.
CREATE INDEX findings_search ON findings USING gin (search);

CREATE TABLE searches (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    universe_id text NOT NULL REFERENCES universes(id),
    query       text NOT NULL,
    results     integer NOT NULL,
    searched_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX searches_recent ON searches (universe_id, id DESC);

-- Queries ORACLE has already looked further for, so that it does so once.
CREATE TABLE reaches (
    universe_id text NOT NULL REFERENCES universes(id),
    query       text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (universe_id, query)
);
