# The whole computer without the internet

ELSEWHERE itself has been cut off from the internet and tested. What has not been done is to run everything, Docker and Ollama included, on a computer that has no
connection at all. That needs somebody to pull the plug. It takes about fifteen minutes.

## Before

- ELSEWHERE is installed and has been started once with a connection, so that the database image and the model are there.
- Print this or open it on a phone.
- Close anything that syncs.

## A. By hand, with the release

1. Start ELSEWHERE, then close it with *Settings, Condition, Close ELSEWHERE*.
2. **Disconnect.** Turn on flight mode *and* pull the network cable. Check: a website you have never opened must not load.
3. Restart the computer. This is the honest way: nothing is left in memory.
4. Start Docker Desktop if it does not start by itself. It may complain about signing in or updates, which does not matter.
5. Run `elsewhere-start.cmd`.

| | What to do | What should happen | ✓ |
|---|---|---|---|
| 1 | Look at the door | It opens within a minute. The typefaces are as before | |
| 2 | *Settings, Condition* | NEXUS, archive and model are fine | |
| 3 | Open the Dream Economy, and a page you have not opened | It is written in half a minute or so | |
| 4 | Look for a world with a few words of your own | It is found in one to three minutes. *Listen again* if the signal is lost | |
| 5 | Step through, follow a link, search for something, *Look further out* | Pages come, the search finds some | |
| 6 | Write to somebody | They answer | |
| 7 | *Chronicle, Let a year pass* | Things have happened | |
| 8 | *Settings, Archive, Make a backup*, then *Check it* | It is whole | |
| 9 | Close ELSEWHERE, start it again | Everything is as you left it | |
| 10 | Write down the time each took | | |

6. Connect again.

If something fails: *Settings, Condition, Show the log, Copy it*, and the folder `.run`. Write down the step.

## B. By program, with the source

This goes through a longer path by itself, and refuses to run while the internet can be reached. In the folder of the source, still connected:

```powershell
cd apps\browser
npx playwright install chromium   # once
npm run build
ollama list                       # qwen3:4b has to be there, and Ollama running
$env:OFFLINE_REHEARSAL = '1'; npm run offline; Remove-Item Env:OFFLINE_REHEARSAL
```

That was a rehearsal, with the internet still there: it shows that the test itself works and proves nothing else. Now disconnect, check that no website loads, and:

```powershell
npm run offline
```

It ends with `PASSED: still offline, and nothing was requested from anywhere else.` or says what went wrong. It uses a database of its own and leaves yours alone.

## What to report

Date, Windows version, whether A and B passed, the times, and anything odd. Then the line about this in [known-limitations.md](known-limitations.md) and [the release notes](releases/v0.1.0-alpha.md) can go.
