# Installing ELSEWHERE

## What it needs

| | Least | Good |
|---|---|---|
| Memory | 8 GB | 16 GB |
| Graphics card | none | NVIDIA with 4 GB or more |
| Disk | 6 GB free | 10 GB |
| System | Windows 10 or 11, 64 bit | the same |

Linux and macOS: see below. More in [hardware.md](hardware.md).

Three programs that are not part of ELSEWHERE do some of the work: **Docker Desktop** runs the database your worlds are kept in,
**Ollama** runs the language model, and **uv** fetches Python. You do not have to know how to use any of them. The internet is needed
to install, and once to fetch the model. After that it is not.

## Windows

1. Unpack `elsewhere-0.1.0-alpha.zip` where it can stay, such as `C:\Users\you\ELSEWHERE`. Your worlds do not go into this folder, but backups do.
2. Run **`elsewhere-install.cmd`**. It says what is missing, how large it is, and asks before each download. You can say no, get something
   yourself, and run it again.
   - Windows may warn that it does not know the file, because this release is not signed. *More info*, then *Run anyway*.
   - Docker's installer asks for an administrator, and usually for a restart. Run `elsewhere-install.cmd` again afterwards.
3. Run **`elsewhere-start.cmd`**, or ELSEWHERE from the Start menu. The first time takes a few minutes, as the database is fetched (150 MB).
4. A window opens. *Let the instrument show you round* checks this computer, and fetches the model (2.5 GB) when you say so.

To close it: *Settings, Condition, Close ELSEWHERE*, or `elsewhere-stop.cmd`. Closing only the window leaves it running, and opening it again is then immediate.

`elsewhere-install.cmd -Check` only looks, and changes nothing.

## Linux and macOS

Install [Docker](https://docs.docker.com/get-docker/), [Ollama](https://ollama.com/download) and [uv](https://docs.astral.sh/uv/), then:

```sh
chmod +x elsewhere.sh
./elsewhere.sh install    # asks before it downloads ELSEWHERE's own packages
./elsewhere.sh            # start. Also: stop, status, doctor
```

**These have been tried less.** The engines are tested on Linux in a container and the script is checked there. Nobody has yet
used the whole of ELSEWHERE on either system.

## A new version

1. Make a backup: *Settings, Archive*.
2. Close ELSEWHERE, unpack the new version into a new folder, and copy `.env` and `backups` from the old one.
3. Run `elsewhere-install.cmd` and start it. It backs the archive up by itself before it changes anything in it.

An older version does not open an archive that a newer one has changed. It says so and leaves it alone.

## Removing it

Close ELSEWHERE and delete its folder. Your worlds are still in Docker, in a volume called `elsewhere_archive`. **This deletes them for good:**
`docker volume rm elsewhere_archive`. Docker, Ollama and uv are removed like any other program, and the model with `ollama rm qwen3:4b`.
