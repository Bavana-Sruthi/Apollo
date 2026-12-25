# When something is wrong

First: *Settings, Condition* shows what is running, and the log. If ELSEWHERE does not open at all, run this in its folder:

```
apps\nexus\.venv\Scripts\python.exe apps\launcher\elsewhere.py doctor
```

(`./elsewhere.sh doctor` elsewhere.) It says what is missing and what to do, and changes nothing. Logs are in the folder `.run`.

| What you see | Why | What helps |
|---|---|---|
| *ELSEWHERE is not installed yet* | Its packages are missing | `elsewhere-install.cmd` |
| *Port 3000 is in use* | Another program has it, often a development server | Close that, or set the variable `ELSEWHERE_PORT` to another number. Open tabs are remembered for each port separately |
| *Docker did not become ready* | Docker Desktop wants something: an agreement, an update, or WSL | Open Docker Desktop and see. Then start again |
| *The archive did not start* | Often port 5432 is used by another PostgreSQL | Stop the other one while you use ELSEWHERE |
| *The model is not here yet* | It has not been fetched | *Settings, Writing, Fetch*. It goes on from where it stopped |
| *The line is dead* | NEXUS fell over | Wait a few seconds, it is started again. If not, start ELSEWHERE again |
| *This computer ran out of memory* | The model did not fit | Try again: it asks for less. Close something large. Or *Runs on: Processor* |
| Pages take minutes | The model is on the processor | *Condition* says so. Free some memory, then *Try the graphics card again* |
| *The signal kept breaking up* | The small model lost the thread | *Listen again*. It goes on from what had come through |
| *… did not come through* | As above, for a page | *Try again* |
| A page is odd, or contradicts another | The model is small, and not everything can be checked | *Editions, Listen for a new edition* |
| Windows warns about the file | The release is not signed | Compare its SHA-256 with `SHA256SUMS` |
| Everything is gone | Another archive, or the Docker volume was deleted | *Settings, Archive* for backups. `docker volume ls` should show `elsewhere_archive` |

To start over with everything as it came but your worlds kept: *Settings, Writing, Back to how it came*.
