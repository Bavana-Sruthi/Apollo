# Milestone 01.5: what was measured

One laptop, 24 and 25 December 2026: Ryzen 5 5600H, 16 GB RAM (1 to 3 GB free), RTX 3050
Laptop with 4 GB, Ollama 0.40.25, all models Q4_K_M. Times are wall clock. Every run used a
scratch database. Raw results are in `apps/nexus/benchmarks/results`.

## Raw speed: `benchmarks.speed`

| Model | Context | GPU layers | Writes, tok/s | Reads, tok/s | First call, s | VRAM, MB | Ollama RAM, MB |
|---|---|---|---|---|---|---|---|
| qwen3:4b | 8192 | auto | 7.3 | 775.0 | 34.0 | 2279 | 2545 |
| qwen3:4b | 4096 | auto | 11.8 | 840.6 | 26.0 | 2323 | 1919 |
| qwen3:4b | 4096 | 99 | 30.7 | 1344.9 | 15.6 | 3111 | 1114 |
| qwen3:4b | 3072 | 99 | 30.4 | 1332.9 | 13.1 | 2965 | 1113 |
| mistral:7b-instruct | 8192 | auto | crashed | | | 2221 | 3842 |
| mistral:7b-instruct | 4096 | auto | 5.3 | 357.2 | 38.8 | 2305 | 3370 |
| mistral:7b-instruct | 4096 | 24 | 9.0 | 430.6 | 28.2 | 3551 | 2126 |
| llama3.2:latest | 8192 | auto | 22.3 | 1315.1 | 42.9 | 2373 | 1824 |
| llama3.2:latest | 4096 | auto | 33.6 | 1580.5 | 15.3 | 2315 | 1276 |
| llama3.2:latest | 4096 | 99 | 40.4 | 1823.4 | 11.0 | 2521 | 1051 |

Left alone, Ollama kept 16 of the 37 layers of qwen3:4b off the GPU at 8192 tokens. All of it fits at 4096 tokens of
context, and is then 4 times faster than the old 8192 setting. Mistral 7B does not fit.

## Where the time went before

qwen3:4b, old pipeline, three pages: 406 s a page on average. WEAVER took 73% of it and CANON
27%. Two of the three pages were written twice because CANON objected to the first draft. Nearly
all of it was output: about 1,000 tokens of HTML and CSS per draft at 5 to 7 tokens a second.

## Seconds per page: `benchmarks.pages`

Same addresses, instructions and order. Each run starts with the model unloaded. llama3.2 and
mistral ran just before two last fixes, a longer limit per line and tidier prices. qwen3:4b was
run on both versions: 21.0 s a page before those fixes, 20.5 s after.

| Page | Before, qwen3:4b | Now, qwen3:4b | Now, llama3.2 | Now, mistral 7B |
|---|---|---|---|---|
| dreambank.uni | 396.2 | **25.6** | 18.2 | 80.0 |
| nightmarket.uni | 270.9 | **15.3** | 13.5 | 65.4 |
| dreambank.uni/overdrafts | 551.9 | **23.8** | 19.8 | 63.9 |
| insomnia.club | not run | **21.2** | 14.8 | 62.5 |
| dreamwatch.uni | not run | **21.5** | 14.0 | 65.5 |
| sleepedia.uni/great-insomnia | not run | **17.2** | 19.2 | 66.1 |
| quietferry.uni | not run | **20.1** | 14.3 | 55.7 |
| ministry-of-sleep.uni/licences | not run | **19.1** | 12.7 | discarded |

Before, mistral took 606.5 s for dreambank.uni and was stopped there. Its last page now is left
out because another benchmark was running at the same time.

| Model, now | Page, s | WEAVER, s | CANON, s | WEAVER tok/s | Peak VRAM, MB | Peak Ollama RAM, MB |
|---|---|---|---|---|---|---|
| qwen3:4b | 20.5 | 17.7 | 2.0 | 46 | 3113 | 2457 |
| llama3.2:latest | 15.8 | 13.0 | 2.1 | 60 | 2523 | 1796 |
| mistral:7b-instruct | 65.6 | 58.9 | 5.8 | 13 | 3553 | 2308 |

## Writing ahead: `benchmarks.prefetch`

| | Seconds |
|---|---|
| First page, nothing prepared | 15.49 |
| Reading time until a likely next page is ready | 20.9 |
| Opening that page | **0.08** |
| Opening another page while one is being written ahead | 18.98 |

## CANON: `benchmarks.canon`

132 hand-labelled claims. 65 were used while designing the rules. The other 67 were scored once
the design was frozen, and nothing was changed afterwards. The same author wrote the claims and
the rules, and all claims are about one universe, so expect somewhat worse elsewhere.

| Held-out claims | Right | Contradictions caught | Harmless claims rejected | Seconds |
|---|---|---|---|---|
| Before: qwen3:4b judges everything | 48/67 | 32/33 | 18/34 | 92.5 |
| Rules alone | 49/67 | 16/33 | 1/34 | 0 |
| **Now: rules, then qwen3:4b** | **60/67** | 30/33 | 4/34 | 32.1 |
| Rules, then llama3.2 | 55/67 | 25/33 | 4/34 | 21.3 |
| Rules, then mistral 7B | 61/67 | 29/33 | 2/34 | 62.5 |

The rules settle 40 of the 67 without a model. The new way misses 2 more contradictions than the
old one, and wrongly rejects 14 fewer harmless claims.

## Writing quality

Judged by reading every page, not blind, so this is an opinion.

- **qwen3:4b** follows the format and the voice best, and invents the best oddities. It repeats
  founding facts too often and sometimes does nonsense arithmetic.
- **mistral 7B** is tidy but bland, closer to real-world marketing, and 3 times slower.
- **llama3.2** is fastest and least reliable: raw HTML in its text, an invented Swiss phone
  number, "đ2.25%".

What still gets through: contradictions stated in prose that the rules do not recognise. The
model is only asked about the facts a page lists, not about every sentence.

## Decisions

- qwen3:4b stays the default for both engines.
- The model writes words as JSON and LOOM does the layout. Whole-page HTML is still available
  with `PAGE_FORMAT=html`.
- Asking the model to reason first was tried for CANON and dropped: over 6 minutes for 5 claims
  at the old settings.
