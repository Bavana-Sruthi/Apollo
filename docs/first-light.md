# Milestone 08: is it ready?

Nothing was added to ELSEWHERE. What was there was tried, and what a release needs beside the program was made. 25 December 2026.

## What was found, and put right

| | |
|---|---|
| **The icon was the logo of Next.js** | It came with the template the interface began from, and is somebody else's trademark. Now it is ELSEWHERE's own star |
| No notices for the work of others | `THIRD_PARTY_NOTICES.md`, written from the lock files. The release is not built if it is out of date |
| The version was not the same everywhere | `0.1.0-alpha`, and `0.1.0a0` where Python wants it so |
| `elsewhere-stop.cmd` closed ELSEWHERE and then reported an error | It reports how it went |

## What was tried

`scripts/validate_release.py` takes the ZIP itself through 45 checks with the real model: the file and what is in it, installing, starting, who can reach it, a page, a world, a letter, search, time, falling over, closing and opening with
every row the same, backing up and putting back, and connections to the outside. The result is in `dist/validation.json`. It passes all but one, which is that there is no `LICENSE`.

- **Not exposed**: NEXUS and Ollama listen on this computer's own two addresses, PostgreSQL on one of them. None answered at the addresses this laptop has in networks.
- **No secrets** in the archive or in any commit. No personal paths or addresses, other than an author's in his own copyright notice.
- **The bill of materials** is valid by the schema of CycloneDX 1.6: 47 components.
- **The Dream Economy**: worlds, sites and facts in the real archive have the same hash before and after, and the file it comes from has not changed since the first commit.
- 617 engine tests and 9 browser tests.
- The offline test was rehearsed with the internet still there, and works.

## What stands in the way of publishing

1. **There is no licence.** [Advice](licensing.md). Only the owner can decide.
2. **It has never been installed on a computer that did not already have Docker, Ollama and uv.** The part of the installer that fetches those has not run. [How to test it](testing-second-computer.md).
3. **The whole computer has not been disconnected.** [How to test it](testing-offline.md).

The first has to be settled. The second should be: it is what a stranger meets first. The third is likely to go well, as every part has been watched and nothing connected to the outside.

## What does not, but has to be said

Not signed. Windows 10, Linux and macOS not tried. The database image is fetched by its tag and may be newer than the one tested with. These are in the [known limitations](known-limitations.md).

## When a licence has been chosen

1. Add `LICENSE`, put its name into the README, the release notes and the text for GitHub, and commit.
2. `scripts/release.py`, then `scripts/validate_release.py`: 45 of 45. Put the checksum into the text for GitHub.
3. Merge into `main`, and there: `git tag -a v0.1.0-alpha -F docs/releases/tag-v0.1.0-alpha.txt`
4. **With approval only**: `git push origin main v0.1.0-alpha`, and the release on GitHub, as a draft first.

The tag is prepared and not made, because it has to be on the commit with the licence.
