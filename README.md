# ELSEWHERE

A browser for internets that do not exist. Each universe has its own laws,
history and websites. A page is written the first time someone opens its address,
then saved, so it is the same every time after that.

Built so far (Milestone 06): the portal, the browser shell, one handcrafted universe
(U-00001, The Dream Economy), and the GENESIS, WEAVER, LOOM, CANON, ORACLE, ECHO, CHRONOS, ANOMALY and ARCHIVE engines.

At the portal you can name a charted reality, tune to an ID nobody has charted
(`U-20417`), describe a world, or press *Surprise me*. Inside one, type an address, or words to search that universe's internet. Under each page are the people you can write to, and its *Chronicle* says what has happened there. Now and then
something on a page does not belong to it. You can touch it, or not.

## Run it

Needs Docker, Node 20.19 or later, [uv](https://docs.astral.sh/uv/) and
[Ollama](https://ollama.com/download). Everything runs on this computer. After
the downloads it needs no internet, account or API key.

On Windows, once `ollama pull qwen3:4b` is done:

- **`elsewhere-start.cmd`** starts everything, builds the browser if it has changed,
  and opens it.
- **`elsewhere-stop.cmd`** closes it all. Nothing in the archive is lost.

It runs its own Ollama on port 11435 (or the next free one), with a cap on the prompts Ollama would
otherwise keep in memory, and stops only what it started itself. Any other Ollama is left alone. Logs are in
`.run`.

### By hand, for development

```sh
cp .env.example .env
ollama pull qwen3:4b
docker compose up -d --wait

# one terminal
cd apps/nexus && uv run python -m services.meaning   # once: 30 MB of word vectors, for search
uv run uvicorn api.main:app --port 8000

# another
cd apps/browser && npm install && npm run dev
```

Open http://localhost:3000 (use `localhost`, not `127.0.0.1`).

A new page takes about 20 seconds on a 4 GB laptop GPU, and pages written ahead
of time open at once. Reopening a saved page is instant and works without Ollama. http://localhost:8000/health says whether the model is ready.

## The model

Set in `.env`, then restart NEXUS:

- `WEAVER_MODEL` writes pages and `CANON_MODEL` checks them. `qwen3:4b` is a
  the default because it fits a 4 GB GPU entirely. Models that do not fit are
  several times slower: see [the measurements](docs/benchmarks-01.5.md).
- `OLLAMA_NUM_CTX` and `OLLAMA_GPU_LAYERS` decide whether it fits. If it does not,
  NEXUS lets Ollama split the work, and as a last resort uses the processor.
- `PREFETCH_PAGES` is how many links of the page being read are written ahead of
  time. This keeps the GPU busy while you read. 0 turns it off.

Providers live in `services/providers`. Each only turns a request into streamed
text. Validation, retries and call records are shared, in `services/llm.py`. A paid
Anthropic provider is included but off; `.env.example` shows how to turn it on.
Nothing falls back to it, and Ollama's cloud-hosted models are refused.

### Memory

NEXUS checks the computer's memory every few seconds. When it is short, writing
ahead pauses and the model leaves memory soon after use. When it is very short, the
model leaves once nobody has asked for anything for 20 seconds. A page you asked for
is always finished. http://localhost:8000/health shows the current state.

Ollama keeps every prompt it has seen in memory, up to 8 GB. If you use NEXUS with
an Ollama you started yourself, start that one with `LLAMA_ARG_CACHE_RAM=0`.

### NEXUS in Docker

```sh
docker compose --profile docker up -d --build --wait
```

It reaches Ollama on the host at `host.docker.internal:11434`. Stop any NEXUS
already running on port 8000 first.

## How a page is made

1. The browser asks NEXUS (`apps/nexus/api`) to visit an address.
2. If ARCHIVE (`services/archive.py`, PostgreSQL) has the page, it is returned.
3. Otherwise WEAVER (`engines/weaver`) has the model write the page's words as
   JSON, from the laws, the facts that matter to this page, and the link that led
   here. This happens in the background, one page at a time, while the browser
   keeps asking and shows the progress.
4. CANON (`engines/canon`) checks the words. Rules settle most claims for free; the
   model is asked only about claims they cannot settle. Lines that contradict canon
   are cut out.
5. LOOM (`engines/loom`) lays the words out as one of nine kinds of website. A
   site's look is chosen when its first page is written and never changes.
6. The HTML and CSS are sanitized. No scripts, forms or external files survive.
7. Page, links and facts are saved in one transaction.

In quiet moments WEAVER writes the likeliest next pages, starting with a link the
pointer rests on, and stops as soon as somebody asks for something else. Those
drafts, and the facts in them, are not part of the world until someone opens them.

Every page has editions. A new one says things differently, but facts are only
ever added, so nothing other pages rely on changes, and old editions are kept.

The browser shows pages in a sandboxed iframe with no script permission and a
content security policy that blocks all loading.

## How a universe is found

1. The ID, and the wish if there is one, give a **seed**. The seed fixes the
   coordinates (`engines/genesis/coordinates.py`): the year, the strange thing about
   the place, its government, machines, landscape and temper, the sounds of its names
   and the ending of its addresses. It also fixes how the place looks
   (`identity.py`): five palettes, habits of design and a sigil. No model is involved,
   so worlds differ even though a small model tends to repeat itself.
2. The model surveys the place in four short stages: laws, order, memory, wires. Each
   answer is checked and repaired, or asked for again with the reason. Each stage is
   saved, so looking goes on after a restart, and a page somebody wants can be
   written between two stages.
3. The founding facts are derived from the answers, so they agree with each other. An
   inspection puts history, customs and technology to the model again, against the
   laws, in two opposite ways, and a third time where the answers differ. What two of
   them reject is left out. If too little is left, there is no universe.
4. Only then does the universe exist, in one transaction, with its canon and five
   sites. No pages are written until somebody opens them.

Tuning to the same free ID again gives the same coordinates, but the model may
describe them differently. A universe stays as it is once it is found.

## How a search works

Searching never runs the model. ORACLE (`engines/oracle`) keeps an index in PostgreSQL of every page
somebody has opened, and of every address only known from a link or a site's description. It is
brought up to date at the start of each search, so nothing else has to maintain it.

1. **Expansion.** The fact closest to the query says what people there call the thing: someone who
   asks for the interest rate also gets the lull rate.
2. **Retrieval.** PostgreSQL full-text search looks for all of the words, for any of them, and for
   the local name. pgvector compares meanings.
3. **Ranking.** Words that few pages have count for more. The four scores are added up, each as a
   share of the best of its kind. Pages that are linked to more, already open, or named exactly like
   the query move up, and one site cannot fill the page.
4. **Reaching further.** If there is little to find, the model reports four or five pages about it
   that nobody has come across, on sites that become part of the world. That happens once for each
   query, and when memory is short only if you ask for it. A page is written when somebody opens it,
   and WEAVER is told what the search result promised.

`"exact phrase"`, `-without` and `site:host` work as you would expect. Searches are kept for each
universe, behind the *Search* button.

Meanings come from a table of word vectors that is read from disk, not from a second model, which
would make Ollama unload the first. Without the table, search goes by words alone.
Measurements: [docs/benchmarks-03.md](docs/benchmarks-03.md).

## How somebody answers

The people a page leads to are named beneath it: whoever answers for the site, people the page
mentions, and whoever posted there. ECHO (`engines/echo`) turns one of them into a person when you
first write to them, and they stay that person.

1. **Who they are.** The model gives them a name, a small life, opinions and ties to people already
   known. Dice decide their work, temper and way of writing, because left alone a small model makes
   everybody curt. Somebody the canon knows keeps their name and work. The dead and the sleeping do
   not answer.
2. **What they know.** For each fact of the universe it is settled once whether they are sure of it,
   have only heard it, or know nothing of it: from their work, their site, what everybody there
   knows, and a little rumour. Facts they do not know are never put in front of the model, so they
   cannot slip out. When you ask about one, they are told only that they do not know. They may guess,
   and be wrong.
3. **An answer** is written from a few laws, the facts closest to your message, pages of their own
   site, their opinions and ties, and what they remember of you. It arrives sentence by sentence.
   Before you see one it is checked: not against a law, not in the voice of a machine, not something
   they keep repeating.
4. **What they remember.** Your name, what you said about yourself, and promises are kept. After ten
   messages the older ones are summed up, so a correspondence can go on for as long as you like.
   Every message stays in the archive.

**Nothing they say becomes canon.** It is kept with the letters, and no page, search or other person
ever sees it. A site decides the paper: banks and offices have an enquiries form, forums private
messages, and everybody else letters. *Letters* lists everybody you have written to.

ECHO uses the model that writes pages, one thing at a time. An answer goes before writing ahead.
Measurements: [docs/benchmarks-04.md](docs/benchmarks-04.md).

## How time passes

Every universe found from now on has a clock of its own (`engines/chronos`). At first a world day is a real
hour. *Chronicle* shows what has happened, and holds time still, lets it run, changes how fast, or
lets a season or a year pass at once. **Universes made before CHRONOS, the Dream Economy among them, stand
still until you let time run there.**

1. **Nothing runs while nobody is there.** When somebody comes back, the days since are simulated in
   one go and saved together. Ten years take under a second. After a longer absence only ten years
   have passed.
2. **No model is involved.** What is due waits in a priority queue: accounts every quarter, something new
   in trade, rule, manners, works and land every few weeks, and whatever follows from what has
   happened. A lean stretch can lead to a shortage, that to a protest, and that to a rule being
   withdrawn, and each event knows its cause.
3. **People are not simulated.** A universe is five levels (prosperity, order, trust, learning, land), a
   standing for each institution, prices, posts and who holds them, rules, and the dead.
4. **It is the same every time.** Chance is a hash of the seed and of what is being decided. Ten years at
   once and 3650 single days give the same history, on Windows and on Linux.
5. **The past is kept.** Events are only ever added, each with its cause, its effects and a hash that
   includes the one before. The state is the sum of the effects. Facts hold from one day until
   another; an event can end one and add the next, and the database refuses any other change.
6. **An event has to be possible.** The dead do nothing, nobody holds two posts, a rule can only be
   withdrawn if it exists, nothing repeats itself too soon, nothing is made up about anything the
   laws mention, and CANON has the last word.
7. **The model adds one thing**, when somebody reads the chronicle and it is at hand: a development
   nobody would have put in a table. It must pass the same checks and the inspection, and is saved as an
   input, so history can still be worked out again without the model.

The other engines live in the present. WEAVER knows today's year, prices and office holders; a page
says how old it is and what it does not know yet, and a new edition takes that in while the old one is
kept. ORACLE finds reports of events, which are written when somebody opens them. In ECHO, news takes a
few days to reach people, some only as hearsay and some not at all. The dead no longer answer.

`CHRONOS_PACE` in `.env` sets how fast new universes start. Measurements and decisions:
[docs/benchmarks-05.md](docs/benchmarks-05.md).

## What lies between universes

Most universes touch one or two others, and sometimes something is in the wrong one: a line in another hand on a
page, an extra sheet with a letter, a search result without an address, a signal. ANOMALY
(`engines/anomaly`) decides what, and keeps it apart from the universes, which know nothing of it. Whatever you touch is
kept in the *Journal*; the *Atlas* draws only what you have found out. There is no list of tasks, no score and no hint, and
nothing is lost by ignoring all of it.

1. **The multiverse is a graph.** When a universe is found, its seed decides what it touches among those already there,
   and whether that brings a mystery. The same universes in the same order always give the same graph.
2. **The truth comes first.** Who is one person in two universes, whose hands an object went through, and the five figures
   of a reality that does not answer. Then the fewest statements that leave only that truth. Then where each
   is found, so that one leads to the next.
3. **It is proven before anybody hears of it.** A check walks the whole way knowing only what it has read. A
   mystery with a clue out of reach, two answers, or a clue too many is thrown away.
4. **The words of a clue are the logic**, put into sentences without a model. The model is only asked to describe the
   object, once, is told nothing else, and is refused if it says anything that could be taken for a clue.
5. **Universes stay apart.** What does not belong is laid over a page or beside a letter when it is shown. It is never in
   the page, the search index, canon or a prompt. One thing gets through: once you have found out that two
   people are the same, each has dreamt of the other's name.
6. **A hidden reality** cannot be guessed or come across by chance. Tune to it once its figures can be worked out, and
   GENESIS finds it.

**Universes from before ANOMALY, the Dream Economy among them, are sealed.** *Let it be reached*, in the Atlas, opens
one, for good. `MULTIVERSE_SEED` in `.env` fixes what the multiverse grows from. Measurements and decisions:
[docs/benchmarks-06.md](docs/benchmarks-06.md).

## Universes

Each universe has its own time, sites, pages, editions, facts, visits, searches, people, letters and events. They share
a database, where every row belongs to one universe and foreign keys refuse any link
between two. What concerns more than one of them is in tables of its own, which only `services/between.py` touches.

Authored universes live in `universes/handcrafted/*.yaml` and are loaded once, when
NEXUS first sees their ID. Later edits to the file do not change a universe that
already exists. `universes/canon/*.yaml` holds the checks CANON can make without a
model. Those are read from disk each time and can be improved freely.

Universes are stored in the `elsewhere_archive` Docker volume.
**`docker compose down -v` deletes them all.** Plain `down` does not.

## Tests

```sh
cd apps/nexus && uv run pytest       # engines; uses its own database
cd apps/nexus && uv run pytest -m live   # asks the real Ollama one question
cd apps/browser && npm run e2e       # visits, restarts everything, compares; solves a mystery
cd apps/browser && npm run offline   # real model, no internet; see e2e/offline.mjs
cd apps/nexus && uv run python -m benchmarks.sealed   # real model, NEXUS cut off from the internet
```

To run parts of the engine tests at the same time, give each its own `TEST_SLOT`, which is its own database.

Only `live`, `offline` and `sealed` call a model. Benchmarks are in `apps/nexus/benchmarks`. The browser test restarts the Postgres container.
