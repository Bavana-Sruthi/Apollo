# ELSEWHERE

A browser for internets that do not exist. Each universe has its own laws,
history and websites. A page is written the first time someone opens its address,
then saved, so it is the same every time after that.

Built so far (Milestone 01): the portal, the browser shell, one handcrafted
universe (U-00001, The Dream Economy), and the WEAVER, CANON and ARCHIVE engines.

## Run it

Needs Docker, Node 20.19 or later, [uv](https://docs.astral.sh/uv/) and
[Ollama](https://ollama.com/download). Everything runs on this computer. After
the downloads it needs no internet, account or API key.

```sh
cp .env.example .env
ollama pull qwen3:4b
docker compose up -d --wait

# one terminal
cd apps/nexus && uv run uvicorn api.main:app --port 8000

# another
cd apps/browser && npm install && npm run dev
```

Open http://localhost:3000 (use `localhost`, not `127.0.0.1`).

A new page takes minutes on a small GPU. Reopening a saved page is instant and
works without Ollama. http://localhost:8000/health says whether the model is ready.

## The model

Set in `.env`, then restart NEXUS:

- `WEAVER_MODEL` writes pages and `CANON_MODEL` checks them. `qwen3:4b` is a
  starting point; a larger model writes better pages if it fits in memory. Using
  the same model for both avoids reloading it.
- `OLLAMA_NUM_CTX` is how much of the world the model sees. WEAVER trims what it
  sends to fit.
- A 4B model is a weak CANON judge. In tests it caught all 13 planted
  contradictions, but also rejected 9 of 20 harmless claims. The page is
  still saved; those claims just do not become canon.
- If the GPU runs out of memory while loading, NEXUS runs that request on the
  processor instead, which is slower.

Providers live in `services/providers`. Each only turns a request into streamed
text. Validation, retries and call records are shared, in `services/llm.py`. A paid
Anthropic provider is included but off; `.env.example` shows how to turn it on.
Nothing falls back to it, and Ollama's cloud-hosted models are refused.

### NEXUS in Docker

```sh
docker compose --profile docker up -d --build --wait
```

It reaches Ollama on the host at `host.docker.internal:11434`. Stop any NEXUS
already running on port 8000 first.

## How a page is made

1. The browser asks NEXUS (`apps/nexus/api`) to visit an address.
2. If ARCHIVE (`services/archive.py`, PostgreSQL) has the page, it is returned.
3. Otherwise WEAVER (`engines/weaver`) writes it from the universe's canon, the
   linking page, and what other pages have said. This happens in the background,
   one page at a time, while the browser keeps asking and shows the progress.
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
cd apps/nexus && uv run pytest -m live   # asks the real Ollama one question
cd apps/browser && npm run e2e       # visits, restarts everything, compares
```

Only the `live` test calls a model. The browser test restarts the Postgres container.
