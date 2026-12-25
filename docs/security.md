# Security notes

ELSEWHERE runs on one computer for the one person at it. There are no accounts. Whoever can use the computer can read everything in the archive.

## What is trusted, and what is not

| | |
|---|---|
| What the language model writes | Not trusted. Washed by NEXUS before it is saved (no scripts, forms, images or outside addresses), then shown in a frame without permission to run anything, under a policy that loads nothing. Each of the three holds without the others: a browser test puts a hostile page straight into the database and counts what reaches a server listening for it. Nothing does. |
| A packed world or a backup | Not trusted. Size, names, checksums, columns and references are checked; pages are washed again; addresses, colours, sigils, layouts and patterns have to be of the kinds ELSEWHERE writes; the past has to follow from itself. Then all of it goes in, or none. |
| Other websites open in the same browser | Not trusted. NEXUS answers only to the names of this computer, and takes orders only from its own pages (`Host`, `Origin`, `Sec-Fetch-Site`). This also stops DNS rebinding. |
| Other programs on this computer | Trusted. They can reach NEXUS, Ollama and the database as you can. |

A checksum shows that a file is damaged, not who made it. A packed world from a stranger can be *badly written*, and what it says will be read by the model when
new pages are written there, but it cannot reach other worlds, files or the internet.

## What listens

| Port | What | From where |
|---|---|---|
| 3000 | NEXUS and the interface | this computer only |
| 11435 or the next free one | ELSEWHERE's own Ollama | this computer only |
| 5432 | PostgreSQL | this computer only. User and password are `elsewhere`, unless changed in `.env` before the first start |

Nothing is reachable from the network, and nothing should be changed to make it so: there is no sign-in.

## What leaves this computer

Nothing, while you use it. The installer and the button *Fetch* download programs and the model, after asking. No telemetry, no check for
updates. (`opentelemetry-api` is among the packages because another needs it. Alone it does nothing and sends nothing.) The optional paid provider is off, and can only be turned on in `.env`.

## Processes

The launcher ends only processes it started, known by their number *and* the moment they began. A second Ollama of yours is not used or touched.

## Checked for this release (25 December 2026)

`npm audit` and `pip-audit`: no known vulnerabilities. Every commit searched for keys and passwords: none, other than the pattern that looks for them.
What is in the release and what is fetched is listed in `THIRD_PARTY_NOTICES.md` and, for programs, in `sbom.cdx.json` (CycloneDX 1.6). The database image is fetched by its tag, `pg17`, so it can be newer than the one
this was tested with. The release is not signed. Compare its SHA-256 with `SHA256SUMS`.

Something wrong? Until there is an address for it, open an issue without the details and ask for one.
