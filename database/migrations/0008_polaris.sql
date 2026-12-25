-- Pages somebody wants to find again. By address, so that a bookmark outlives editions.
CREATE TABLE bookmarks (
    universe_id text NOT NULL REFERENCES universes(id),
    address     text NOT NULL,
    title       text NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (universe_id, address)
);

-- What has been set in the interface. It wins over `.env`. It is about this computer, so no backup has it.
CREATE TABLE preferences (
    key   text PRIMARY KEY,
    value jsonb NOT NULL
);

-- How often a signal has been taken up again.
ALTER TABLE signals ADD COLUMN tries integer NOT NULL DEFAULT 0;
