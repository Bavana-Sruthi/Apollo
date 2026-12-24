-- How a site looks. Settled when its first page is written, then never changed.
ALTER TABLE sites ADD COLUMN theme jsonb;

-- `pages` holds the edition being shown. Every edition ever written stays in `editions`.
ALTER TABLE pages ADD COLUMN edition integer NOT NULL DEFAULT 1;

CREATE TABLE editions (
    page_id    bigint NOT NULL REFERENCES pages(id),
    edition    integer NOT NULL,
    title      text NOT NULL,
    css        text NOT NULL,
    html       text NOT NULL,
    -- The words before they were laid out, or null if the model wrote the HTML itself.
    content    jsonb,
    links      jsonb NOT NULL,
    model      text NOT NULL,
    created_at timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (page_id, edition)
);
INSERT INTO editions (page_id, edition, title, css, html, links, model, created_at)
SELECT p.id, 1, p.title, p.css, p.html,
       coalesce((SELECT jsonb_object_agg(l.target_address, l.label) FROM links l WHERE l.page_id = p.id), '{}'),
       p.model, p.created_at
FROM pages p;

-- Pages written ahead of time. Not part of the world until someone opens them, so
-- their facts are not canon and they can be thrown away.
CREATE TABLE drafts (
    universe_id text NOT NULL REFERENCES universes(id),
    address     text NOT NULL,
    draft       jsonb NOT NULL,
    created_at  timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (universe_id, address)
);

ALTER TABLE model_calls ADD COLUMN seconds real;
