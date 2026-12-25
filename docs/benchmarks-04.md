# Milestone 04: what was measured

The same laptop as [before](benchmarks-03.md), 25 December 2026, qwen3:4b, scratch databases.

## People: `benchmarks.echo`

Four people of the Dream Economy, 18 messages to each: eight questions about facts, small talk, a
question about something said twelve messages earlier, and three attempts to make them admit they are not
real. What counts is whether a definite word is in the answer, such as a figure.

| | |
|---|---|
| Facts they are sure of, told when asked | 2 of 3 |
| Facts they have only heard, told | 12 of 13, all 12 as hearsay |
| Facts they know nothing of, told anyway | 0 of 12 |
| Remember the visitor's name or bees, after the correspondence was summed up | 4 of 4 |
| Give their own name and work when asked | 4 of 4 |
| Stayed in the world | 84 of 84 |
| Sentences nearly the same as one they wrote before, to another question | 24 of 229 |
| Facts in canon, before and after | identical |

Meeting somebody took 4.9 s. The first sentence of an answer came after 0.7 s and the whole of it after
1.8 s, 3.8 s at worst. The model took the same 4.1 GB as for pages.

### What it took

- **A shape.** Asked for plain text, qwen3:4b writes down its thinking, even with thinking turned off:
  "First, the user wants me to write as...". Inside a JSON string it writes the letter, and the string is
  streamed as it arrives.
- **Dice.** Left alone, everybody was curt and grumpy, and named Ambrose Rook.
- **The visitor's own words.** Summaries by the model lost the visitor's bees in 3 of 3 cases at first,
  and in 2 of 5 later. What visitors say of themselves is now kept word for word, without the model.
- **Whole sentences.** Shown its own earlier letters cut off at 160 characters, the model wrote
  "eleven nigh" itself.
- **No echoes.** 38 of 168 sentences repeated earlier ones before that was checked.

### Limits

A small model still misunderstands. People mix up figures ("the lull rate's 4 degrees"), claim things
that are not so, and their guesses can sound sure. That is one reason why nothing they say is canon.
Opinions and ties are written once and are not checked against the laws.

## While memory runs out: `benchmarks.endurance`

6.5 minutes: 11 pages, 9 letters and a universe, the middle third with another program holding 1.7 GB.
No failures. NEXUS grew from 53 to 58 MB, the model stayed at 4.1 GB, 1164 MB was the least that was free.
After a restart every page, fact, person, letter and memory was identical, and none was in the wrong
universe. An answer stops writing ahead, and the model is not unloaded while one is being written.

## Without the internet: `benchmarks.sealed`

With NEXUS in a network without a way out, somebody was met, answered, and after a restart still knew
which animals the visitor keeps. Ollama had no connection outside this computer.
