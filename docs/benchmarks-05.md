# Milestone 05: what was measured, and what was decided

The same laptop as [before](benchmarks-04.md), 25 December 2026, qwen3:4b. Scratch databases and copies
of universes only: the Dream Economy itself was never given a clock.

## Time: `benchmarks.chronos time`

Six universes for each span, three of them copies of the Dream Economy and three found by GENESIS.

| Span | Simulating | With saving | Slowest | Events | Python memory at most | Saved state |
|---|---|---|---|---|---|---|
| One day | under 0.1 ms | 39 ms | 42 ms | 0 | under 0.1 MB | 0.8 KB |
| One month | 6 ms | 43 ms | 44 ms | 1 or 2 | under 0.1 MB | 1.5 KB |
| One year | 47 ms | 112 ms | 133 ms | 28 | 0.2 MB | 4.6 KB |
| Ten years | 146 ms | 806 ms | 962 ms | 305 | 1.7 MB | 19 KB |

| | |
|---|---|
| Model calls | 0 |
| Ten years of history on disk | 176 KB, 370 events with the quarterly accounts |
| Looking in every day for two years | 32 ms each time, 148 ms at worst |
| Any request when nothing is due | 8 ms more |
| Indexing ten years of reports for ORACLE | 0.6 s, once; a search after that 73 ms |
| Worked out again from the events, and from the seed | identical, for every universe |
| Windows and Linux (in the container) | the same last hash after ten years |

Saving each change by itself took 1.3 s for ten years. Sent together they take 0.8 s.

## What the model adds: `benchmarks.chronos model`

| | |
|---|---|
| Developments that held up | 8 of 9, 9 s in the middle and 28 s when three attempts were needed |
| A new edition that takes the news in | 20 s, like any page |
| A report of an event | 30 s |
| Somebody asked for the news | 5 s |

At first only 4 of 9 held up, because the model kept coming back to the price of bread. Now dice choose
what a development has to do with. GPU memory is as before: the same model, one thing at a time. Once,
with a second program using the GPU, its driver failed ("CUDA error"). NEXUS asked again.

## Under memory pressure: `benchmarks.endurance`

6.3 minutes: 10 pages, 8 letters, a universe, and 4320 world days in two universes, the middle third with
another program holding 640 MB. No failures. NEXUS grew from 53 to 60 MB and the model stayed at 4.1 GB. After a restart every
page, fact, event, person and letter was identical, and none was in the wrong universe. A year and a half took
0.1 s each time.

An earlier run was harsher than meant: the other program had taken 1.2 GB while the model was out of memory,
so that the model did not fit back in. Nothing failed, but it showed an old weakness: after one failed
load NEXUS left the GPU alone for good, and pages took 111 s instead of 20 on the processor. Now it uses what
works for three minutes and then tries the GPU again. That is tested against a stand-in for Ollama;
the run above never came to that point.

## Without the internet: `benchmarks.sealed chronos`

Two years passed (0.5 s), the model added a development (11 s), a new edition took it in (23 s), NEXUS was
restarted, and everything was the same. Ollama had no connection outside this computer.

## Decisions

- **Chance is a hash**, not a random number generator: of the seed, and of the path that led to the
  decision. So it does not matter in what order or in how many steps things are decided, nor which
  version of Python decides them.
- **State is a sum.** Every event carries its effects, even the quarterly drift back towards ordinary,
  which is an event nobody is shown. There is no other way to change the state.
- **Whole numbers only**, as fractions differ between computers.
- **The model's developments are inputs.** They happen on the present day, never in the past, and are
  saved. Working history out from the seed puts them back in, and never asks the model.
- **Causes are real.** An event is in the queue because of its cause, or a level it depends on was last
  moved by it. Some kinds of event cannot happen without one.
- **Facts end, and are not edited.** A trigger in PostgreSQL refuses anything but ending a fact once,
  because of an event. When a price changes, what pages have claimed about the old one ends too. Before
  that was so, a new edition repeated the old price as "still true".
- **The stored universe never changes.** The other engines are given a copy with today's year, people and
  prices, so none of them had to learn about time.
- **Nothing is made up about what the laws mention.** If a law says anything about bells, no event will
  have a bell in it. This is crude and rules out harmless things as well, but needs no model.
- **Old universes stand still** until somebody lets time run there.

## Limits

- The simulation knows about thirty kinds of event. After some decades, their pattern shows.
- Named people grow no older, apart from those who hold a post, and only those can die.
- If the code of the simulation changes, universes keep their history and state, and go on from there
  by the new code. Working the older part out from the seed would then give something else; working it
  out from the events always holds. `test_history_is_the_same_on_every_computer` notices such a change.
- Pages do not update themselves. They say that they are out of date, and a new edition is written when
  somebody asks for it. What a page claims in passing about something that has changed may stay true
  in canon if it is worded in a way the rules do not recognise.
- The model still invents figures in new editions, and now and then something too modern ("an algorithm").
- After more than ten world years away, only ten have passed.
