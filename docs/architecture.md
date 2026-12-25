# How ELSEWHERE is built

```
 a browser window ──── http://localhost:3000 ────┐
                                                 │
 launcher ── starts and watches ──► NEXUS (Python, FastAPI) ──► PostgreSQL with pgvector (Docker)
         └── starts and watches ──► Ollama ◄────┘
```

One process answers everything: NEXUS serves the interface, which is plain files, and the API behind it. All of it listens on this computer only.

| Folder | |
|---|---|
| `apps/browser` | The interface. Next.js, used only to build it: `out` is all that is released. [design-system.md](design-system.md) |
| `apps/nexus/api` | The HTTP surface. `guard.py` decides who may talk to it, `system.py` is settings, diagnostics and backups, `serve.py` runs it |
| `apps/nexus/engines` | GENESIS finds worlds, WEAVER writes pages, LOOM lays them out, CANON keeps them true, ORACLE searches, ECHO is the people, CHRONOS is time, ANOMALY is what lies between |
| `apps/nexus/services` | ARCHIVE (the database), `between.py` (the only one that knows of two worlds at once), `safekeeping.py` (backups and travelling worlds), the model, memory, washing |
| `apps/launcher` | One file, no dependencies. Starts, watches, stops, and says what is missing |
| `database/migrations` | The tables. Applied in order, all or none |
| `universes` | The Dream Economy, written by hand |

## Rules everything keeps to

1. **The archive is the truth.** What was found is never written again. Facts, events and connections are added or ended, never changed, and the database refuses anything else.
2. **Worlds do not know of each other.** Every row belongs to one, and foreign keys refuse a link between two. What concerns two is in tables of its own.
3. **The model proposes, rules decide.** Seeds fix places, colours, history and mysteries. The model writes words, which are checked, repaired, cut or refused.
4. **One thing at a time.** One small model, one request. What somebody waits for goes first, writing ahead stops for it, and nothing runs when nobody is there.
5. **Nothing leaves this computer.**

How each engine works is in the [README](../README.md), and why, with measurements, in the documents called `benchmarks`.

## When something falls over

| What | What happens |
|---|---|
| The model's process dies or does not fit | The next request asks for less: all on the graphics card, then what Ollama thinks best, then the processor. After a while the card is tried again |
| Ollama dies | The launcher starts it again after 1, 2, 5, 10, 20 and then 60 seconds |
| NEXUS dies, or says nothing for over a minute | The same. The interface says that the line is dead, listens, and goes on by itself |
| PostgreSQL is gone | NEXUS says so, and the launcher wakes it |
| The launcher dies | NEXUS sees that nobody holds its input any more and ends. The next start clears up |
| The computer is switched off | PostgreSQL recovers by its own log. Searches for worlds go on where they were |

## Why not …

- **Electron or Tauri**: measured, and not worth their memory next to a model on a 4 GB card. [polaris-spec.md](polaris-spec.md)
- **PostgreSQL without Docker**: the largest saving there is, and the first thing after this release. Same place.
