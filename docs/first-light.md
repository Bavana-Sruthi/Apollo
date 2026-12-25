# Milestone 08: is it ready?

Nothing was added to ELSEWHERE. What was there was tried, and what a release needs beside the program was made. 25 December 2026.

## What was found, and put right

| | |
|---|---|
| **The icon was the logo of Next.js** | It came with the template the interface began from, and is somebody else's trademark. Now it is ELSEWHERE's own star |
| There was no licence | Apache License 2.0, chosen by the owner. `LICENSE` is the text as published, checked against its known checksum. `NOTICE` says whose work ELSEWHERE is |
| No notices for the work of others | `THIRD_PARTY_NOTICES.md`, written from the lock files. The release is not built if it is out of date |
| The version was not the same everywhere | `0.1.0-alpha`, and `0.1.0a0` where Python wants it so |
| `elsewhere-stop.cmd` closed ELSEWHERE and then reported an error | It reports how it went |

## What was tried

`scripts/validate_release.py` takes the ZIP itself through 45 checks with the real model: the file and what is in it, installing, starting, who can reach it, a page, a world, a letter, search, time, falling over, closing and opening with
every row the same, backing up and putting back, and connections to the outside. The result is in `dist/validation.json`. A release has to pass all 45.

- **Not exposed**: NEXUS and Ollama listen on this computer's own two addresses, PostgreSQL on one of them. None answered at the addresses this laptop has in networks.
- **No secrets** in the archive or in any commit. No personal paths or addresses, other than an author's in his own copyright notice.
- **The bill of materials** is valid by the schema of CycloneDX 1.6: 47 components.
- **The Dream Economy**: worlds, sites and facts in the real archive have the same hash before and after, and the file it comes from has not changed since the first commit.
- 617 engine tests and 9 browser tests.
- The offline test was rehearsed with the internet still there, and works.

## What a person still has to do

1. **Install it on a computer that did not already have Docker, Ollama and uv.** The part of the installer that fetches those has never run. It is what a stranger meets first. [How](testing-second-computer.md).
2. **Disconnect the whole computer.** It is likely to go well, as every part has been watched and nothing connected to the outside. [How](testing-offline.md).

## What does not, but has to be said

Not signed. Windows 10, Linux and macOS not tried. The database image is fetched by its tag and may be newer than the one tested with. These are in the [known limitations](known-limitations.md).

## To publish it

`scripts/release.py` makes the ZIP, its checksums, the bill of materials, a manifest of every file, and the text for GitHub, all in `dist`. `scripts/validate_release.py` tries that ZIP. Then, **with the owner's approval only**:

1. On `main`, at the commit the manifest names: `git tag -a v0.1.0-alpha -F docs/releases/tag-v0.1.0-alpha.txt`
2. `git push origin main v0.1.0-alpha`
3. A draft of the release on GitHub, marked as a pre-release, with the files from `dist`.
