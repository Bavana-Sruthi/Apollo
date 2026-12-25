# Milestone 07: what was measured, and what was decided

The same laptop as [before](benchmarks-06.md): Ryzen 5 5600H, 16 GB, RTX 3050 with 4 GB, Windows 11, 25 December 2026, qwen3:4b, Ollama 0.40.25.
Scratch databases, folders and ports only. The real archive was not opened. Packaging is decided in [polaris-spec.md](polaris-spec.md).

## Against the targets: `benchmarks.targets`

The whole of ELSEWHERE as somebody starts it, asked over HTTP, with the real model.

| | Target | Measured, middle | Worst | Times |
|---|---|---|---|---|
| A known page | 200 ms | **22 ms**; 82 ms until it is on the screen | 25 ms | 40 |
| Search | 100 ms | **38 ms** | 188 ms | 40 |
| Search in 10,000 pages | 200 ms | **141 ms** | 507 ms | 48 |
| First words of an answer | 2 s | **0.5 s** | 0.6 s | 5 |
| A whole answer | 5 s | **2.1 s** | 2.2 s | 5 |
| A new page, model loaded | 30 s | **17.7 s** | 18.6 s | 4 |
| A universe | 90 s | **43 s** | 45 s | 3 |
| Ten years | 2 s | **0.19 s** | | 1 |
| A mystery, any of eight shapes | 500 ms | **165 ms** | 327 ms | 100 |
| Atlas of 1,000 universes | 200 ms | **25 ms** | 28 ms | 20 |

All are met. In other runs universes took up to 71 s, and a letter up to 9 s when the first answer could not be used. The door shows 1,000 worlds after about a second, most of it drawing.

**Cold.** First page with the model not loaded: 27 s. ELSEWHERE itself, with Docker running: 3 to 4 s. When Docker has to be started first it takes as long as Docker does, which was not measured.
In the 10,000 pages, indexing takes 64 s once, during which searches answer with what is there.

## What it takes

| | Set aside for it alone | Really in memory |
|---|---|---|
| Launcher | 16 MB | |
| NEXUS, with the interface | 60 to 67 MB | 78 to 98 MB |
| Interface, in the browser | 39 MB for the window, 7 MB of it for ELSEWHERE's own objects | |
| PostgreSQL | 140 to 150 MB in its container, after a thousand worlds | |
| Ollama at rest | 81 MB | 61 MB |
| Ollama with the model | 4.2 GB | 0.85 GB, and 3.1 GB on the card |
| Docker's virtual machine | about 1.5 GB | |

The Node server that was there before took 101 MB. On disk: release 1.1 MB, packages 93 MB, database image 686 MB, model 2.5 GB, a well-used world well under 1 MB, its backup 0.1 MB.
At rest ELSEWHERE uses next to no processor and none of the graphics card.

## For a long time

- `benchmarks.soak`: 3,500 requests in 250 rounds, with new pages, letters and searches. NEXUS stays at 63 MB, a round takes 410 ms at first and 393 at the end, and no job is left over.
- 160 pages one after another in a browser, with the real model's pages: 5.6 MB of objects at first, 7.0 after 80, 7.2 after 160.
- The endurance test that fills the computer's memory was **not** repeated, as this milestone asked for that not to be done.

## What the engines got better at

**CANON, figures and time.** 56 claims were written and labelled before the rules for them, 40 of them held out and looked at once, at the end. Without the model:

| | Before | After |
|---|---|---|
| Held out: contradictions caught | 5 of 20 | **19 of 20** |
| Held out: true claims refused | 0 of 20 | 0 of 20 |
| The 132 older claims: caught | 36 of 63 | 38 of 63 |
| The 132 older claims: refused by mistake | 1 of 69 | 1 of 69 |

The same hand wrote claims and rules, so this shows that they do what they are for, not how they would do on whatever a model may write.

**ECHO, repetition and figures.** Four people, 18 letters each, the same questions, real model:

| | Before | After |
|---|---|---|
| Sentences much like an earlier one of theirs | 24 of 229 | **5 of 196** |
| Invented figures about the world, stated as fact | 1 | 0 |
| Knew something they should not | 0 of 12 | 0 of 17 |
| Remembered the visitor and the bees | 4 of 4 | 3 of 4 |
| Answers that failed | 0 of 72 | 0 of 72 |
| A whole answer | 1.8 s | 1.8 s |

The first attempt changed nothing (17 of 149), and the second made one answer fail and somebody forget. What helped was to compare with the whole correspondence and not only its last letters, and
that one shared word no longer excuses a repetition: in a world of dreams every sentence has a dream in it. One of four forgetting is within what the model does by itself, but it is a small number to say so from.

**ANOMALY.** Eight shapes, from two ways each of asking who, who has it, and where. 100 of 100 mysteries can be solved and are the same when made again; every shape is walked through by a reader who has only the words. The first
of a multiverse keeps the old shape, and all that exist stay as they are.

**GENESIS.** 2 of 7 signals were lost at the first attempt, always over history. Now a lost signal is taken up once by itself, and again when somebody asks, from what had come through.

**CHRONOS.** Ten more kinds of event and more than 200 more things for them to be about, for universes that begin now. Others keep their edition, so their history can still be worked out again: a test holds both.

**LOOM and WEAVER.** Nine cuts for each of nine layouts, for sites in found universes that have no look yet. A line the model writes twice is shown once.

## Safety, tried and not only thought about

- **A hostile page**, put straight into the database past all washing: no script ran, nothing was sent. Another server was listening and counted.
- **17 ways to tamper with a packed world**, five kinds of damage and three broken backups: refused, with the archive unchanged to the last row.
- **Backups**: every table is the same after a restoration, by hash. The archive as it was is set aside. A copy of the real archive, from before POLARIS, was opened: backed up first, and all that was in it the same.
- **Falling over**: NEXUS, Ollama and the launcher were each ended by force while running. The first two were back by themselves, the third left nothing behind.
- **Sealed off** (`benchmarks.sealed`): all four parts passed with the real model and no way to the internet. Ollama was connected to nothing outside.
- `npm audit`, `pip-audit`: nothing known. Every commit searched for secrets: none.

## Tests

617 engine tests: the 482 from before, none of them changed, and 135 more. Nine browser tests, the two from before among them, now against the interface as it is released and not a development build.

| Kind | Which |
|---|---|
| With a stand-in for the model | all 617, and the nine in the browser |
| With real processes and a real Ollama, but no model loaded | the seven of the launcher |
| Real model | `targets`, `echo`, `anomaly model`, and the unpacked release in a browser |
| Real model, NEXUS cut off from the internet | `sealed` |
| Real model, the whole computer disconnected | `npm run offline`. **Not done**: somebody has to pull the plug |

## Decided on the way

- **Nothing is restored over anything.** A backup becomes a database of its own, and then the two change names.
- **Files that come in are held to what ELSEWHERE would have written**, down to patterns: a pattern can be made that takes a lifetime to match.
- **The guide offers itself and does not stand in the way**, unless nothing can be written yet.
- **Ollama is not waited for.** It opens its port at once and answers after six seconds, while it looks at the graphics card. What has been found can be read meanwhile. That took the start from 9.4 to between 3 and 4 seconds.
- **NEXUS holds a line to whoever started it**, and ends when that goes dead. Windows' own way of tying processes together does not work for a Python from the Microsoft Store.
- **Old behaviour is the default in the engines**, and the application asks for the new. So everything that was found before is what it was.
