-- A universe being looked for. It becomes a row in `universes` only once it holds together,
-- so a half-found world can never be entered. What each stage found is kept, so that
-- looking can go on after a restart.
CREATE TABLE signals (
    id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    universe_id text NOT NULL CHECK (universe_id ~ '^U-[0-9]{5}$'),
    seed        bigint NOT NULL,
    wish        text NOT NULL,
    found       jsonb NOT NULL DEFAULT '{}',
    state       text NOT NULL DEFAULT 'seeking' CHECK (state IN ('seeking', 'found', 'lost', 'released')),
    problem     text,
    created_at  timestamptz NOT NULL DEFAULT now()
);
-- Two searches cannot be after the same place.
CREATE UNIQUE INDEX signals_one_per_place ON signals (universe_id) WHERE state = 'seeking';

ALTER TABLE universes ADD CONSTRAINT universes_seed_unique UNIQUE (seed);

-- Every row belongs to one universe, and the database refuses links between two of them.
ALTER TABLE sites ADD CONSTRAINT sites_in_universe UNIQUE (universe_id, id);
ALTER TABLE pages ADD CONSTRAINT pages_in_universe UNIQUE (universe_id, id);
ALTER TABLE pages ADD CONSTRAINT pages_same_universe FOREIGN KEY (universe_id, site_id) REFERENCES sites (universe_id, id);
ALTER TABLE facts ADD CONSTRAINT facts_same_universe FOREIGN KEY (universe_id, page_id) REFERENCES pages (universe_id, id);
ALTER TABLE visits ADD CONSTRAINT visits_same_universe FOREIGN KEY (universe_id, page_id) REFERENCES pages (universe_id, id);
