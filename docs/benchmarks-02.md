# Milestone 02: what was measured

The same laptop as [before](benchmarks-01.5.md), 25 December 2026, qwen3:4b, scratch databases,
the capped Ollama that `elsewhere-start.cmd` runs. Raw results are in
`apps/nexus/benchmarks/results`.

## Why memory kept running out

Windows' own event log named `llama-server.exe` each time, at 5.1 to 5.6 GB. Ollama's runner keeps
every prompt it has seen in memory, up to 8 GB of them. Reserved memory after each of 8 different
prompts, in MB:

| Prompt | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 |
|---|---|---|---|---|---|---|---|---|
| Ollama as installed | 4154 | 4424 | 4732 | 5036 | 5345 | 5650 | 5958 | 6261 |
| With `LLAMA_ARG_CACHE_RAM=0` | 4153 | 4156 | 4156 | 4157 | 4157 | 4157 | 4157 | 4158 |

Speed was the same, 32 to 34 tokens a second. What is left is the model itself: about 3.9 GB
reserved and 0.5 to 0.8 GB in use. No setting tried (memory mapping, batch size, smaller context)
made that noticeably smaller.

Production browser build and NEXUS, with the model unloaded: about 200 MB together.

## Finding a universe: `benchmarks.genesis`

| Place | Wish | Found | Seconds | Founding facts | First page |
|---|---|---|---|---|---|
| U-71765 | a world where it is always the last day of summer | The Last Day | 43.1 | 27 | timetable, 25.7 s |
| U-79494 | a quiet country run by librarians after the sea went away | Tallowreach | 42.6 | 27 | reference, 19.8 s |
| U-48581 | everyone shares one enormous house | Hodu | 42.7 | 29 | ledger, 35.2 s |
| U-95539 | steam-age moon colony obsessed with etiquette | Millreach | 66.5 | 31 | ledger, 17.3 s |
| U-26126 | a city where cats hold public office | Oldcross | 40.6 | 28 | timetable, 22.1 s |
| U-20417 | none, blind | The Salted Lands | 43.6 | 28 | stall, 16.2 s |
| U-73350 | none, blind | The Lake Ring | 53.3 | 30 | stall, 14.9 s |
| U-08112 | none, blind | Wetru | 42.5 | 30 | bureau, 14.4 s |
| U-55901 | none, blind | Slowmarch | 41.5 | 26 | broadsheet, 18.5 s |
| U-61733 | none, blind | The Lake Ring of Timind | 40.0 | 29 | bureau, 18.2 s |

All 10 held together. Average 46 s, from 40 to 66: 38 s for the four stages and 7 s for the inspection.
In an earlier run of the same ten, one was let go because its history failed inspection. A history
that fails is now asked for once more. The first page of a new universe took 20 s on average.

GPU memory peaked at 3113 MB, the same as for pages: one model, used by one stage at a time.

## Inspection

Tried on two found worlds with 4 planted contradictions each.

| Method | Contradictions caught | Good statements rejected | Seconds per world |
|---|---|---|---|
| Reasons written out, one look | 7 of 8 | 12 of 23 | 36 |
| Checklist, one look | 8 of 8 | 11 of 23 | 10 |
| **Checklist, second look at what was doubted** (3 runs) | 19 of 24 | 15 of 69 | 16 |

So about 1 in 5 contradictions in history, customs or technology still gets through, and the laws
themselves are not checked against each other by the model.

## Pages, to see that nothing got slower

The Dream Economy's eight benchmark pages: 21.7 s on average, slowest 28.6 s. In Milestone 01.5 it was
20.5 s, slowest 25.6 s. The model's own variation is of that size.
