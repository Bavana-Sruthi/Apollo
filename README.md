# ELSEWHERE

A browser for internets that do not exist. Each universe has its own laws,
history and websites. A page is written the first time someone opens its address,
then saved, so it is the same every time after that.

Built so far (Milestone 01): the portal, the browser shell, one handcrafted
universe (U-00001, The Dream Economy), and the WEAVER, CANON and ARCHIVE engines.

## Run it

Needs Docker, Node 20.19 or later, and [uv](https://docs.astral.sh/uv/).

```sh
cp .env.example .env
ant auth login   # or set ANTHROPIC_API_KEY, ant CLI: https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart
docker compose up -d --wait

# one terminal
cd apps/nexus && uv run uvicorn api.main:app --port 8000

# another
cd apps/browser && npm install && npm run dev
```

Open http://localhost:3000 (use `localhost`, not `127.0.0.1`).

New pages cost money. `DAILY_SPEND_CAP_USD` in `.env` stops new model calls once
the day's recorded spend reaches it, so one page can overshoot slightly. Every
call is recorded in the `model_calls` table. Reopening a saved page is free.

## How a page is made

1. The browser asks NEXUS (`apps/nexus/api`) to visit an address.
2. If ARCHIVE (`services/archive.py`, PostgreSQL) has the page, it is returned.
3. Otherwise WEAVER (`engines/weaver`) writes it from the universe's canon, the
   linking page, and what other pages have said.
4. The HTML and CSS are sanitized. No scripts, forms or external files survive.
5. CANON (`engines/canon`) checks it, by rule and then by model. A conflict gets
   one rewrite. Claims still in conflict are not added to canon, though the page's
   own text may still mention them.
6. Page, links and facts are saved in one transaction.

The browser shows pages in a sandboxed iframe with no script permission and a
content security policy that blocks all loading.

## Universes

Authored universes live in `universes/handcrafted/*.yaml` and are loaded once, when
NEXUS first sees their ID. Later edits to the file do not change a universe that
already exists.

Universes are stored in the `elsewhere_archive` Docker volume.
**`docker compose down -v` deletes them all.** Plain `down` does not.

## Tests

```sh
cd apps/nexus && uv run pytest       # engines; uses its own database
cd apps/browser && npm run e2e       # visits, restarts everything, compares
```

Neither calls a model. The second one restarts the Postgres container.
