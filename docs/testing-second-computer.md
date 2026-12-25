# On a computer that has never had it

ELSEWHERE has only ever run on the laptop it was made on. This is the test that says whether anybody else can install it. It takes one to two hours, most of it downloads, and is
best done by somebody who has not seen it before while you watch and **do not help**.

## The computer

- Windows 10 (22H2) or 11, 64 bit, at least 8 GB of memory and **15 GB free**, with a connection to the internet. An administrator has to be at hand once, for Docker.
- Without Docker, Ollama, Python, Node or uv, or say which were there.
- If it is a virtual machine, virtualisation inside it has to be possible, or Docker will not run.
- Write down: Windows version, processor, memory, graphics card and its memory, free disk space.

## Take with you

`elsewhere-0.1.0-alpha.zip` and `SHA256SUMS`, on a stick or from wherever it will be published. Nothing else: no source, no `.env`.

## What to do

| | Step | What should happen | Time | ✓ |
|---|---|---|---|---|
| 1 | In PowerShell: `Get-FileHash .\elsewhere-0.1.0-alpha.zip` | The same as in `SHA256SUMS` | | |
| 2 | Unpack it into a folder with a **space** in its name, such as `C:\Users\you\My Games` | | | |
| 3 | Double-click `elsewhere-start.cmd` | It says that ELSEWHERE is not installed yet, and what to run | | |
| 4 | Double-click `elsewhere-install.cmd` | Windows warns about an unknown publisher. *More info, Run anyway* | | |
| 5 | Answer **no** to everything | Nothing is installed, and it says what is missing | | |
| 6 | Run it again and answer **yes** | uv, Docker Desktop and Ollama are installed one after another, each with its size | | |
| 7 | Restart if Docker asks. Start Docker Desktop once and accept its terms | | | |
| 8 | Run `elsewhere-install.cmd` again | The rest is fetched. It says that everything is there | | |
| 9 | Start ELSEWHERE from the Start menu | The database is fetched (150 MB), then a window opens. The guide opens by itself, because the model is not there | | |
| 10 | Go through the guide. Say yes to the model (2.5 GB). Press *Stop* half way, then go on | It goes on from where it was | | |
| 11 | Find a world from the last page of the guide | One to three minutes, longer without a graphics card | | |
| 12 | Read three pages, write one letter, search once, let a year pass | | | |
| 13 | *Settings, Condition*. Take a picture | Memory, graphics card and model are right for this computer | | |
| 14 | Make a backup, find another world, put the backup back | The second world is gone, and the first is as it was | | |
| 15 | Close ELSEWHERE from *Condition*. Look in the Task Manager | No `python` or `ollama` of ELSEWHERE is left | | |
| 16 | Restart the computer, start ELSEWHERE | Everything is as it was | | |
| 17 | On another device in the same network, open `http://<address of this computer>:3000` | **Nothing answers** | | |
| 18 | Remove it as [installation.md](installation.md) says | | | |

## What counts

**It may be published** if 1 to 17 work without help. Anything the person had to ask is a fault in the installer or the guide, even if it worked in the end: write it down in their words.

**Watch for**: antivirus programs that hold the files back, a company's rules against `winget` or scripts, Docker without WSL, names with letters outside ASCII in the path of the user, 125% and 150% screen
scaling, a computer without an NVIDIA card.

If something fails, keep the folder `.run`, a picture of what was on the screen, and what `elsewhere-install.cmd -Check` says.
