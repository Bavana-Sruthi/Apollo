# Milestone 03: what was measured

The same laptop as [before](benchmarks-02.md), 25 December 2026, qwen3:4b, scratch databases.

## Finding things: `benchmarks.oracle`

26 pages of the Dream Economy and two sets of queries, all written by hand. Most queries avoid the
words of the page they are after ("get my money back" for "No refunds"). The ranking was adjusted on
the first set only. The second was written before that and used once.

| | First place, 28 queries | Mean reciprocal rank | First place, 20 kept aside | Mean reciprocal rank |
|---|---|---|---|---|
| Words alone | 15 | 0.67 | 11 | 0.67 |
| Meaning alone | 20 | 0.80 | 14 | 0.77 |
| Both | 20 | 0.81 | 13 | 0.75 |
| **Both, with local names** | 21 | 0.84 | 13 | 0.75 |

Both together are clearly better than words. On paraphrases like these they are no better than meaning
alone; what words add is names, quotes and operators. Merging by position (reciprocal rank fusion)
gave 0.73 on average over the weights tried, sharing out scores 0.80. One-word queries whose word is
nowhere on the page ("underage") are the weakest spot.

Word vectors: `potion-base-8M` (30 MB) did as well as `potion-retrieval-32M` (129 MB).

## Speed and memory

| | |
|---|---|
| A search over 21 opened pages and everything they link to | 35 ms, slowest of 150: 88 ms |
| NEXUS before searching | 53 MB, the same as in Milestone 02 |
| NEXUS after 150 searches | 57 MB |
| Model loaded by a search | never |

A first version read the vectors with numpy, which set aside 360 MB more. It is gone.

## Reaching further

Real model, universes from the endurance test. It took 7 to 10 seconds, 12 to 16 with the inspection
that keeps out what breaks a law, and mostly brought 3 to 5 sites nobody had come across. For "lost umbrellas" in
Mothdyke Isles, where bells are illegal: *Lost Umbrellas: A Silent Inventory*, whose entries are marked by
the finder's rhythm. The page was written in 17 s when it was opened, and says so too.

Limits: the inspection misses about 1 contradiction in 6, as in Milestone 02.
