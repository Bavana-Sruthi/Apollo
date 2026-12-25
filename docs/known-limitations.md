# Known limitations of v0.1.0-alpha

This is an alpha. Make backups.

**Installing**
- Not signed, so Windows warns about it. There is no single installer: Docker, Ollama and uv are installed as programs of their own.
- Docker Desktop takes about 1.5 GB of memory, needs an administrator once, and is not free for large companies.
- Tried on one Windows 11 laptop, which had Docker, Ollama and uv already. The installer has never had to fetch those. Windows 10: not tried.
- **Linux and macOS are not supported yet.** Linux: engines and script were tried in a container. macOS: not at all.
- Not tried with the entire computer disconnected. ELSEWHERE itself, cut off from the internet, works.
- The database image is fetched by its tag, so it may be newer than the one this was tested with.
- No updates by itself.

**What is written**
- One small model writes everything. It is sometimes flat, repeats turns of phrase across worlds, and now and then brings in something from ours.
- CANON catches contradictions about figures, dates, prices and the dead by rules, and asks the model about the rest, which it judges less well. Some get through.
- The rules for figures were tested on claims written by the same hand as the rules.
- New editions still invent figures about things nobody has settled. That is allowed, but can surprise.
- People state fewer invented figures than before, not none.
- Only English.

**Worlds**
- A signal can be lost: 2 of 7 were at the first attempt while this was measured. One more attempt is made by itself, and *Listen again* goes on from there.
- History knows about forty kinds of event. Worlds found before this version keep to the first thirty.
- Mysteries have eight shapes and eighteen objects. The first is always of the plainest shape.
- A clue may send you to where you have already been.

**The rest**
- Open tabs are kept by the browser, not in the archive, and so are not in backups.
- A conclusion in the journal can be tried again without a penalty.
- On a screen narrower than a tablet everything works, but it was made for a desk.
- Somebody else who uses this computer can read the archive.
