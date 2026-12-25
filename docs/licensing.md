# The licence

**ELSEWHERE is under the Apache License 2.0**, chosen by its owner on 25 December 2026. Copyright 2026 Bavana Sruthi. The same goes for everything in this repository that was written for it, The Dream Economy
among it. The text is in [LICENSE](../LICENSE), exactly as the Apache Software Foundation publishes it, and who made ELSEWHERE is in [NOTICE](../NOTICE).

Whoever passes it on, changed or not, keeps `LICENSE`, `NOTICE` and `THIRD_PARTY_NOTICES.md` with it, and says in changed files that they were changed.

What follows is what the choice was made from. It is not legal advice.

## What the parts allow

| | |
|---|---|
| In the release: Next.js, React, Motion, Zustand, Tailwind CSS, core-js (MIT), SWC helpers (Apache 2.0), two typefaces (OFL 1.1) | Any licence for ELSEWHERE. Their notices have to come along, which `THIRD_PARTY_NOTICES.md` does |
| Fetched when installed: Python packages (MIT, BSD, Apache 2.0, PSF, MPL 2.0), PostgreSQL and pgvector (PostgreSQL licence), word vectors (MIT), Qwen3 4B (Apache 2.0) | The same. They are not in the release |
| psycopg (LGPL 3.0) | The same, as it is used unchanged, as a package of its own that anybody can replace. If ELSEWHERE is ever packed into one program file, look at this again |
| Docker Desktop | Not free for larger companies. This concerns whoever installs it, and is said in the installation guide |

Nothing found rules out any of the choices below. The typefaces may not be sold by themselves. What the model writes is not restricted by its licence.

## The choices

| | Others may | Good if |
|---|---|---|
| **Apache 2.0** | do nearly anything, also in closed products, if they keep the notices. Gives and protects patent rights, and does not give away the name | you want it to be used widely, with a little more certainty than MIT |
| **MIT** | the same, in twenty lines and without a word about patents or names | you want the shortest there is |
| **AGPL 3.0** | use and change it, but whoever passes it on or runs it for others has to publish their changes | you want everything built from it to stay open |
| **None, "all rights reserved"** | nothing without asking | you are not sure yet. A test release is then only for those you allow in writing |

**Recommended, and chosen: Apache 2.0**, unless it matters to you that others keep their changes open. Then AGPL 3.0. It is easy to become more permissive later and hard to become less so.
