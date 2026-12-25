# Milestone 06: what was measured, and what was decided

The same laptop as [before](benchmarks-05.md) (16 GB, RTX 3050 with 4 GB), 25 December 2026, qwen3:4b, Ollama 0.40.25.
Scratch databases only. The Dream Economy in the real archive was not touched.

## Graphs: `benchmarks.anomaly logic`

| Universes | Connections | Joining | Shortest way | Parts that hang together | Longest way seen |
|---|---|---|---|---|---|
| 100 | 88 | 0.1 ms | 0.01 ms | 0.02 ms | 7 steps |
| 1,000 | 924 | 1.6 ms | 0.1 ms | 0.3 ms | 9 |
| 10,000 | 13,332 | 17 ms | 1.4 ms | 5 ms | 14 |
| 100,000 | 133,332 | 199 ms | 16 ms, 71 at worst | 118 ms | 11 |

In memory, without the database. The two larger graphs are random ones of the same density, not grown by joining.

## Mysteries

| 300 mysteries | |
|---|---|
| Solvable, and identical when made again | 300 of 300 |
| Making one, proof included | 101 ms in the middle, 318 ms at worst |
| The whole proof (order, places, one answer, nothing superfluous, a walk) | 41 ms, 104 ms at worst |
| The walk alone | 7 ms |
| Clues in each | 9 to 14, 11.3 on average |
| Where they are | 1248 pages, 921 signals, 634 letters, 600 searches |
| Windows and Linux (in the container) | the same twelve mysteries, by hash. A test holds the hash |

## A large multiverse: `benchmarks.anomaly archive 1000`

1,000 universes, 939 connections, 404 mysteries, 4.7 MB on disk, no model calls.

| | In the middle | At worst |
|---|---|---|
| A universe joins, with its mystery if it brings one | 30 ms | 376 ms |
| What a page costs more, with or without something on it | 5 ms | 7 ms |
| What a search costs more | 4 ms | 9 ms |
| Keeping something | 21 ms | 111 ms |
| The atlas | 29 ms | 31 ms |
| A route in it | 5 ms | 6 ms |
| A journal with 40 mysteries, every clue found | 300 ms | 306 ms |
| Everything worked out again from the seed, and proven | 59 s, once | |

The last happens only in tests and on request, never while anybody waits.

## The model's part: `benchmarks.anomaly model`

It describes an object in about 1.3 s. Five of six objects had a description within three attempts. The lens "that shows the
room a minute ago" never did, because the model said "before" each time, and that word is refused as it could be read as a clue.
Such a mystery keeps a plain title.

## Without the internet: `benchmarks.sealed anomaly`

Six universes in a network without a way out, and a visitor (`benchmarks/visitor.py`) who is given nothing but the texts
NEXUS shows. It followed a signal, five pages, a letter and three searches, drew both conclusions, worked out the five
figures and tuned to the place. Pages took 14 to 19 s and the letter 26 s, with the page it was about. NEXUS was restarted before the last
step and journal and atlas were the same. The hidden universe took 71 s. Ollama had no connection outside this computer.

In a first run GENESIS lost the hidden universe's signal, which can happen to any signal: the model gave too few
historical events. What has been solved stays solved, so one can tune again, which gave a universe the next time.

`npm run e2e` does the same by hand in a real browser with a stand-in model, in 17 s.

## Back to the GPU after a crash: `benchmarks.recovery`

This was left open by [CHRONOS](benchmarks-05.md): it had only been tested against a stand-in. Now with the real Ollama, one
that was started for this. Only its own model process was ended, three times, while it answered, and no memory was taken.

| | Seconds | The model is | Could still be set aside |
|---|---|---|---|
| As usual | 10.5, with loading | 100% on the GPU | 535 MB |
| First crash | | next try: what Ollama thinks best | 4581 MB |
| Second crash | | next try: the processor | 4567 MB |
| Third crash | | the processor still | 4494 MB |
| Straight afterwards | 20.6 | 0% on the GPU | 1250 MB |
| Before it is time | 18.4 | 0% | 1329 MB |
| **When it is time** | **9.7, with loading** | **100% on the GPU** | 511 MB |
| From then on | 3.1 | 100% | 483 MB |

It waited 45 s instead of three minutes here. The length of the wait is covered by a test with a clock of its own.

What was found out on the way:

- **Ollama reports a crash in other words than NEXUS knew**: "forcibly closed by the remote host", "cudaMalloc failed".
  Those counted as ordinary errors, so NEXUS never stepped down. Now they are recognised.
- **Trying in vain is expensive.** With too little memory each failed load costs the better part of a minute, and a first
  attempt at this measurement never reached the GPU at all. NEXUS now looks at how much Windows can still set aside,
  and waits twice as long after each try that fails, up to half an hour.
- **In Docker it looked at the wrong computer.** NEXUS sees the memory of its container, not of the computer Ollama runs on, and
  might never have tried again. If Ollama is not on the same machine, it now relies on the waiting alone.

What remains: about 4.2 GB have to be free to set aside, physical memory and page file together. While other programs
hold more than that, NEXUS stays on the processor. That is a limit of the computer, not something it can recover from.

## Tests

482 engine tests: the 409 from before, and 73 more. In four parts at the same time they take 75 s instead of 137. Two browser tests.
Together they cover offline use, replay, persistence and isolation: a hash of every table of every universe is the same before and
after a mystery is played.

## Decisions

- **Logic, then places, then words.** A clue is a constraint; its sentence is made from it by a table in which no two
  constraints read alike. So a clue cannot be wrong or ambiguous, and no model can make it so.
- **Few clues, each needed.** Any that could be left out is, apart from the sum of the figures, which keeps the proof fast.
- **Connections are rows, never inferences.** Tables of their own, with a trigger that refuses any change except
  finding, telling and opening. The database refuses a connection to a universe that is not open.
- **A universe's face is frozen when it joins**: names, addresses, laws. Mysteries are made from it, so whatever CHRONOS does
  later cannot break one. If the person who should pass on a clue has died, it is on their site instead.
- **CANON is asked** before a habit is said of anybody. Nothing is said about a thing the laws mention.
- **Overlays, not edits.** An archived page never contains a clue, and a letter's writer never learns of what came with it.
- **Historical parallels are found, not made up**: the two most alike events in two connected histories, by CHRONOS's kinds and dates or by
  ORACLE's word vectors. They are looked for when a visitor learns of the connection, and are no part of any puzzle.
- **Old universes stay sealed** until somebody opens them. Isolation is the default.
- **No quest log.** No tasks, counts, rewards or hints. A wrong conclusion fades, and a right one made too early is not accepted.
- **Nothing runs in the background.** The model is asked once for each object, when its page in the journal is read.

## Limits

- All mysteries have the same three parts: who, in what order, and where. After several, the pattern shows. There are
  eighteen objects.
- Conclusions can be tried one after another without a penalty once all clues for them are found.
- A clue can send a visitor to a place they have been before, as something new may be there. Nothing says so.
- With only one open universe there is nothing between. The first mystery needs two that touch, and about 3 in 10 never touch any.
- Which parallel is shown depends on what has happened by the time it is looked for, so it is kept, but cannot be worked out again from the seed.
- If the code that makes mysteries changes, those that exist stay as they are, but could no longer be worked out again.
- The endurance test under memory pressure and the test with the whole computer disconnected (`npm run offline`) were not repeated.
