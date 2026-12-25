<!-- The text for the release on GitHub. Title: ELSEWHERE v0.1.0-alpha: First Light. Tag: v0.1.0-alpha. Mark it as a pre-release.
     Files: elsewhere-0.1.0-alpha.zip, elsewhere-0.1.0-alpha.cdx.json, elsewhere-0.1.0-alpha.manifest.json, SHA256SUMS.
     Before publishing: take the copy release.py puts into dist, which has the checksum, and read "Not tested yet" again. -->

*The internet of worlds that never existed.*

An instrument that tunes to realities that never were, and lets you browse their internet: their websites, their people, their history. All of it is invented, by a language model on
**your own computer**. No account, no cloud, no cost, and no internet once it is installed.

**This is an alpha for Windows.** Make backups.

### Install

1. Download **`elsewhere-0.1.0-alpha.zip`** below and unpack it where it can stay.
2. Run `elsewhere-install.cmd`. It asks before it downloads anything. (Windows warns about an unknown publisher: the release is not signed.)
3. Run `elsewhere-start.cmd` and let the instrument show you round.

Needs Windows 10 or 11, 8 GB of memory (better 16) and 6 GB of disk. An NVIDIA card with 4 GB makes it about six times faster. Docker Desktop, Ollama and uv are installed if you agree;
Docker Desktop needs a paid plan in larger companies.

[Installation](https://github.com/Bavana-Sruthi/Apollo/blob/v0.1.0-alpha/docs/installation.md) ·
[Guide](https://github.com/Bavana-Sruthi/Apollo/blob/v0.1.0-alpha/docs/user-guide.md) ·
[Troubleshooting](https://github.com/Bavana-Sruthi/Apollo/blob/v0.1.0-alpha/docs/troubleshooting.md) ·
[Known limitations](https://github.com/Bavana-Sruthi/Apollo/blob/v0.1.0-alpha/docs/known-limitations.md) ·
[Security](https://github.com/Bavana-Sruthi/Apollo/blob/v0.1.0-alpha/docs/security.md)

### Not tested yet

- Any computer but one Windows 11 laptop
- Linux and macOS as a whole. There is a script, and no promise
- With the entire computer disconnected from the internet

If you try it on something else, please say how it went.

### Files

| | |
|---|---|
| `elsewhere-0.1.0-alpha.zip` | ELSEWHERE |
| `elsewhere-0.1.0-alpha.cdx.json` | What it is made of, for programs (CycloneDX 1.6) |
| `elsewhere-0.1.0-alpha.manifest.json` | Every file in the ZIP with its checksum, and the commit it was made from |
| `SHA256SUMS` | Checksums of all three |

`SHA256 CHECKSUM  elsewhere-0.1.0-alpha.zip`

Copyright 2026 Bavana Sruthi. [Apache License 2.0](https://github.com/Bavana-Sruthi/Apollo/blob/v0.1.0-alpha/LICENSE). The work of others in it: `THIRD_PARTY_NOTICES.md`.
