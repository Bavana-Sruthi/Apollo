"""Starts ELSEWHERE, looks after it, and stops it. Needs nothing but Python, and is the same on Windows, Linux and macOS.

    elsewhere.py start [--no-window]    everything, then a window
    elsewhere.py stop                   everything that `start` started, and nothing else
    elsewhere.py status                 what is running
    elsewhere.py doctor [--json]        what is missing, and what to do about it

`start` leaves a supervisor behind. It owns NEXUS and an Ollama of its own, starts either again if it falls over, and ends when
NEXUS is told to stop. If the supervisor itself is ended by force, NEXUS notices and ends, and Windows ends Ollama. Elsewhere
the next `start` or `stop` does.

A process is only ever ended if its number and the moment it began are those that were written down, because numbers are given out again.
"""
import argparse
import ctypes
import errno
import json
import os
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
import webbrowser
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUN = Path(os.environ.get("ELSEWHERE_RUN", ROOT / ".run"))
STATE, NEXUS, BROWSER = RUN / "launcher.json", ROOT / "apps" / "nexus", ROOT / "apps" / "browser"
PORT = int(os.environ.get("ELSEWHERE_PORT", "3000"))  # what somebody has open in a browser is remembered for this address
OLLAMA_PORTS = range(11435, 11445)  # never 11434, where an Ollama that is used for something else is left alone
WINDOWS, MAC = sys.platform == "win32", sys.platform == "darwin"
RESTART, STOP, RESTART_ALL = 75, 76, 77  # how NEXUS says what it wants when it ends, see api.system
GIVE_UP, WITHIN = 5, 300  # restarts within so many seconds. After that it waits longer each time
HIDDEN = {"creationflags": subprocess.CREATE_NO_WINDOW} if WINDOWS else {}


class Trouble(Exception):
    """Something somebody can do something about. The text says what."""


def say(text: str = "") -> None:
    print(f"  {text}" if text else "", flush=True)


# Processes

def birth(pid: int) -> str | None:
    """When a process began, in whatever way this system counts, or None if it is not running."""
    if WINDOWS:
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.restype = ctypes.c_void_p
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            return None
        try:
            code, times = ctypes.c_ulong(), [ctypes.c_ulonglong() for _ in range(4)]
            kernel.GetExitCodeProcess(ctypes.c_void_p(handle), ctypes.byref(code))
            fine = kernel.GetProcessTimes(ctypes.c_void_p(handle), *map(ctypes.byref, times))
            return str(times[0].value) if fine and code.value == 259 else None
        finally:
            kernel.CloseHandle(ctypes.c_void_p(handle))
    try:
        fields = Path(f"/proc/{pid}/stat").read_text(encoding="utf-8").rpartition(")")[2].split()
        return None if fields[0] == "Z" else fields[19]
    except OSError:
        pass
    if Path("/proc/self/stat").exists():
        return None
    told = subprocess.run(["ps", "-o", "stat=,lstart=", "-p", str(pid)], capture_output=True, text=True).stdout.split(None, 1)
    return told[1].strip() if len(told) == 2 and not told[0].startswith("Z") else None


def ours(entry: dict | None) -> bool:
    return bool(entry) and birth(entry["pid"]) == entry["born"]


def end(entry: dict, patience: float = 10) -> bool:
    """Ends a process we started, and those it started. True once it is gone."""
    if not ours(entry):
        return True
    if WINDOWS:
        subprocess.run(["taskkill", "/PID", str(entry["pid"]), "/T", "/F"], capture_output=True, **HIDDEN)
    else:
        import signal

        for how in (signal.SIGTERM, signal.SIGKILL):
            try:
                os.killpg(entry["pid"], how)  # it was started as the head of a group
            except OSError:
                break
            until = time.monotonic() + patience / 2
            while ours(entry) and time.monotonic() < until:
                time.sleep(0.1)
    until = time.monotonic() + patience
    while ours(entry) and time.monotonic() < until:
        time.sleep(0.1)
    return not ours(entry)


def bundle() -> int | None:
    """On Windows, something that ends every process put into it when this one ends, however it ends."""
    if not WINDOWS:
        return None

    class Limits(ctypes.Structure):
        _fields_ = [("times", ctypes.c_int64 * 2), ("flags", ctypes.c_uint32), ("sizes", ctypes.c_size_t * 2), ("active", ctypes.c_uint32), ("affinity", ctypes.c_size_t),
                    ("classes", ctypes.c_uint32 * 2), ("io", ctypes.c_uint64 * 6), ("memory", ctypes.c_size_t * 4)]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.restype = ctypes.c_void_p
    job, limits = kernel.CreateJobObjectW(None, None), Limits()
    limits.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    kernel.SetInformationJobObject(ctypes.c_void_p(job), 9, ctypes.byref(limits), ctypes.sizeof(limits))
    return job


def tie(job: int | None, process: subprocess.Popen) -> None:
    if job:
        ctypes.WinDLL("kernel32").AssignProcessToJobObject(ctypes.c_void_p(job), ctypes.c_void_p(int(process._handle)))


# What was written down

def read_state() -> dict:
    try:
        return json.loads(STATE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write_state(state: dict) -> None:
    RUN.mkdir(parents=True, exist_ok=True)
    draft = STATE.with_suffix(f".{os.getpid()}.part")
    draft.write_text(json.dumps(state, indent=1), encoding="utf-8")
    for _ in range(20):  # somebody may be reading it at this moment, which Windows minds
        try:
            return os.replace(draft, STATE)
        except PermissionError:
            time.sleep(0.05)
    draft.unlink(missing_ok=True)


# Looking around

def answers(url: str, timeout: float = 3) -> dict | None:
    """What NEXUS or Ollama says, or None. An error in words is an answer too."""
    try:
        with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url, timeout=timeout) as reply:
            return json.loads(reply.read() or b"{}")
    except urllib.error.HTTPError as error:
        try:
            return {"status": "error", **json.loads(error.read() or b"{}")}
        except ValueError:
            return {"status": "error"}
    except (OSError, ValueError):
        return None


def taken(port: int) -> bool:
    """Tries to have it for a moment. Knocking instead would take Windows two seconds for each port nobody is at."""
    for family, host in ((socket.AF_INET, "127.0.0.1"), (socket.AF_INET6, "::1")):
        try:
            with socket.socket(family, socket.SOCK_STREAM) as probe:
                if WINDOWS:
                    probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
                else:
                    probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                probe.bind((host, port))
        except OSError as error:
            if error.errno in (errno.EADDRINUSE, errno.EACCES, 10048, 10013):
                return True  # anything else means that this computer has no such address
    return False


def find(tool: str) -> str | None:
    """A program, also where installers put it before anybody has signed in again."""
    if found := shutil.which(tool):
        return found
    local, files = Path(os.environ.get("LOCALAPPDATA", "~")).expanduser(), Path(os.environ.get("ProgramFiles", "C:/Program Files"))
    places = {"ollama": [local / "Programs/Ollama/ollama.exe", Path("/usr/local/bin/ollama"), Path("/Applications/Ollama.app/Contents/Resources/ollama")],
              "docker": [files / "Docker/Docker/resources/bin/docker.exe", local / "Programs/DockerDesktop/resources/bin/docker.exe", Path("/usr/local/bin/docker"),
                         Path("/Applications/Docker.app/Contents/Resources/bin/docker")]}
    return next((str(place) for place in places.get(tool, []) if place.is_file()), None)


def docker(*words: str, timeout: float = 300) -> tuple[bool, str]:
    tool = find("docker")
    if not tool:
        return False, "Docker is not installed."
    try:
        done = subprocess.run([tool, *words], cwd=ROOT, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=timeout, **HIDDEN)
        return done.returncode == 0, (done.stdout + done.stderr).strip()
    except (OSError, subprocess.TimeoutExpired) as error:
        return False, str(error)


def python() -> Path:
    return NEXUS / ".venv" / ("Scripts/python.exe" if WINDOWS else "bin/python")


def interpreter() -> tuple[str, dict[str, str]]:
    """What to run Python with, and the variables it needs. On Windows the one in `.venv` only starts another, which nobody would be
    watching, so the other is started directly and told where it belongs."""
    if WINDOWS:
        try:
            home = next(line.partition("=")[2].strip() for line in (NEXUS / ".venv" / "pyvenv.cfg").read_text(encoding="utf-8").splitlines() if line.partition("=")[0].strip() == "home")
            if (real := Path(home) / "python.exe").is_file():
                return str(real), {"__PYVENV_LAUNCHER__": str(python())}
        except (OSError, StopIteration):
            pass
    return str(python()), {}


def install_with() -> str:
    return "elsewhere-install.cmd" if WINDOWS else "./elsewhere.sh install"


def doctor() -> list[dict]:
    """Everything ELSEWHERE needs, whether it is there, and what to do if not. Changes nothing."""
    out = []

    def check(what: str, fine: bool, said: str, advice: str = "", needed: bool = True) -> None:
        out.append({"what": what, "ok": fine, "needed": needed, "said": said, "advice": "" if fine else advice})

    free, model_there = shutil.disk_usage(ROOT).free / 1e9, any((Path(os.environ.get("OLLAMA_MODELS", Path.home() / ".ollama" / "models")) / "manifests").rglob("qwen3/4b"))
    wants = 2 if model_there else 6
    check("Disk", free > wants, f"{free:.1f} GB free", f"Make room: about {wants} GB are needed{' to go on' if model_there else ' for the model, the database and Docker'}.")
    check("ELSEWHERE's packages", python().is_file(), "installed" if python().is_file() else "missing", f"Run {install_with()}.")
    check("Interface", (BROWSER / "out" / "index.html").is_file(), "built" if (BROWSER / "out" / "index.html").is_file() else "missing",
          "Use a release, or build it: cd apps/browser, npm ci, npm run build.")
    there = find("docker")
    running = bool(there) and docker("info", timeout=25)[0]
    check("Docker", bool(there), "installed" if there else "missing", f"Run {install_with()}, or get it from https://docs.docker.com/get-docker/.")
    if there:
        check("Docker is running", running, "yes" if running else "no", "It is started when ELSEWHERE is. If that fails, open Docker Desktop yourself and wait until it is ready.", needed=False)
    model = find("ollama")
    check("Ollama", bool(model), "installed" if model else "missing", f"Run {install_with()}, or get it from https://ollama.com/download.")
    vectors = NEXUS / ".vectors" / "model.safetensors"
    check("Word vectors", vectors.is_file(), "there" if vectors.is_file() else "missing", f"Search goes by words alone without them. {install_with()} fetches them (30 MB).", needed=False)
    mine = ours(read_state().get("supervisor"))
    busy = not mine and taken(PORT)
    check(f"Port {PORT}", not busy, "ELSEWHERE is running" if mine else "used by another program" if busy else "free",
          "Close the program that uses it, perhaps a development server, or set ELSEWHERE_PORT to another number.")
    return out


# Starting

def prepare() -> None:
    """Everything that has to be there before anything can run."""
    if not python().is_file():
        raise Trouble(f"ELSEWHERE is not installed yet. Run {install_with()}.")
    if not find("ollama"):
        raise Trouble(f"Ollama is not installed. Run {install_with()}, or get it from https://ollama.com/download.")
    if not (ROOT / ".env").exists() and (ROOT / ".env.example").exists():
        shutil.copy(ROOT / ".env.example", ROOT / ".env")
    interface()
    if taken(PORT):
        raise Trouble(f"Port {PORT} is in use by another program, perhaps a development server. Close it, or set ELSEWHERE_PORT to another number.")
    if not docker("info", timeout=25)[0]:
        wake_docker()
    say("Opening the archive.")
    fine, said = docker("compose", "up", "-d", "--wait", "archive")
    if not fine:
        raise Trouble(f"The archive (PostgreSQL in Docker) did not start:\n  {said[-600:]}")


def interface() -> None:
    """Built once for a release. In a copy of the source it is built again whenever it has changed."""
    page, npx = BROWSER / "out" / "index.html", shutil.which("npx")
    sources = [file for name in ("app", "components", "lib", "stores", "public") for file in (BROWSER / name).rglob("*") if file.is_file()]
    stale = (BROWSER / "node_modules").is_dir() and page.is_file() and any(file.stat().st_mtime > page.stat().st_mtime for file in sources)
    if page.is_file() and not (stale and npx):
        return
    if not npx:
        raise Trouble("The interface is missing. Use a release of ELSEWHERE, or install Node and run: cd apps/browser, npm ci, npm run build.")
    say("Building the interface, because it has changed.")
    if not (BROWSER / "node_modules").is_dir():
        raise Trouble("Run this once: cd apps/browser, npm ci")
    done = subprocess.run([npx, "next", "build"], cwd=BROWSER, capture_output=True, text=True, encoding="utf-8", errors="replace", **HIDDEN)
    if done.returncode:
        raise Trouble(f"Building the interface failed:\n{(done.stdout + done.stderr)[-1200:]}")


def wake_docker() -> None:
    if not find("docker"):
        raise Trouble(f"Docker is not installed. Run {install_with()}, or get it from https://docs.docker.com/get-docker/.")
    desktops = [Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Docker/Docker/Docker Desktop.exe",
                Path(os.environ.get("LOCALAPPDATA", "~")).expanduser() / "Programs/DockerDesktop/Docker Desktop.exe"] if WINDOWS else []
    app = next((place for place in desktops if place.is_file()), None)
    if app:
        subprocess.Popen([str(app)], close_fds=True)
    elif MAC:
        subprocess.run(["open", "-a", "Docker"], capture_output=True)
    else:
        raise Trouble("Docker is not running. Start it, then try again. On most Linux systems: sudo systemctl start docker")
    say("Starting Docker. This can take a minute or two.")
    until = time.monotonic() + 240
    while not docker("info", timeout=25)[0]:
        if time.monotonic() > until:
            raise Trouble("Docker did not become ready. Open Docker Desktop to see why, then try again.")
        time.sleep(2)


def start(window: bool = True) -> None:
    state = read_state()
    if ours(state.get("supervisor")) and (answers(f"http://127.0.0.1:{state['port']}/alive", 8) or {}).get("status"):
        say("ELSEWHERE is running already.")
        return show(state["port"]) if window else None
    clear_up(state)
    prepare()
    RUN.mkdir(parents=True, exist_ok=True)
    for old in RUN.glob("*.log"):  # one older copy of each, so that a log never fills the disk
        if old.stat().st_size > 5_000_000:
            os.replace(old, old.with_suffix(".old"))
    write_state({"port": PORT, "said": "starting"})
    with open(RUN / "launcher.log", "ab") as log:
        apart = {"creationflags": subprocess.CREATE_NO_WINDOW | subprocess.CREATE_NEW_PROCESS_GROUP | getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0)} if WINDOWS else {"start_new_session": True}
        tool, variables = interpreter()
        command, apart["env"] = [tool, str(Path(__file__).resolve()), "supervise"], {**os.environ, **variables}
        try:
            child = subprocess.Popen(command, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=log, close_fds=True, **apart)
        except OSError:  # whoever started us does not let anything stay behind. Then it stays as long as they do
            apart["creationflags"] &= ~subprocess.CREATE_BREAKAWAY_FROM_JOB
            child = subprocess.Popen(command, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=log, stderr=log, close_fds=True, **apart)
    say("Waking the instruments.")
    until = time.monotonic() + 90
    while True:
        state = read_state()
        if state.get("said") == "ready":
            break
        if state.get("said", "").startswith("failed") or child.poll() is not None or time.monotonic() > until:
            stop(quiet=True)
            raise Trouble(f"ELSEWHERE did not start. {state.get('said', '').removeprefix('failed: ')}\n  The last thing NEXUS said:\n{tail(RUN / 'nexus.log')}\n  More is in {RUN}.")
        time.sleep(0.1)
    say(f"Ready at http://localhost:{PORT}")
    if window:
        show(PORT)


def tail(path: Path, lines: int = 8) -> str:
    try:
        return "\n".join("    " + line for line in path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:])
    except OSError:
        return "    (nothing)"


def show(port: int) -> None:
    """A window without tabs or address bar if there is a browser that can do that, else an ordinary tab."""
    url = f"http://localhost:{port}/"
    if browser := app_browser():
        try:
            subprocess.Popen([*browser, f"--app={url}"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, close_fds=True)
            return
        except OSError:
            pass
    webbrowser.open(url)


def app_browser() -> list[str] | None:
    if WINDOWS:
        import winreg

        def value(root, path: str, name: str = "") -> str:
            try:
                with winreg.OpenKey(root, path) as key:
                    return winreg.QueryValueEx(key, name)[0]
            except OSError:
                return ""

        usual = value(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\Shell\Associations\UrlAssociations\http\UserChoice", "ProgId").lower()
        names = sorted(("msedge.exe", "chrome.exe", "brave.exe"), key=lambda name: name.removesuffix(".exe") not in usual)
        for name in names:
            for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
                if (at := value(root, rf"Software\Microsoft\Windows\CurrentVersion\App Paths\{name}")) and Path(at.strip('"')).is_file():
                    return [at.strip('"')]
        return None
    if MAC:
        return next((["open", "-na", name, "--args"] for name in ("Google Chrome", "Microsoft Edge", "Brave Browser", "Chromium") if Path(f"/Applications/{name}.app").is_dir()), None)
    return next(([found] for name in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge", "brave-browser") if (found := shutil.which(name))), None)


# Looking after it

class Child:
    """NEXUS or Ollama: started, watched, and started again if need be."""

    def __init__(self, name: str, command: list[str], folder: Path, variables: dict[str, str], job: int | None = None):
        self.name, self.command, self.folder, self.variables, self.job = name, command, folder, variables, job
        self.process: subprocess.Popen | None = None
        self.entry: dict | None = None
        self.falls: list[float] = []
        self.not_before = 0.0

    def start(self) -> None:
        with open(RUN / f"{self.name}.log", "ab") as log:
            log.write(f"\n--- {datetime.now().isoformat(timespec='seconds')}\n".encode())
            self.process = subprocess.Popen(self.command, cwd=self.folder, env={**os.environ, **self.variables}, stdin=subprocess.PIPE, stdout=log, stderr=log,
                                            **(HIDDEN if WINDOWS else {"start_new_session": True}))
        tie(self.job, self.process)  # NEXUS also ends by itself once nobody holds the other end of its input, on any system
        self.entry = {"name": self.name, "pid": self.process.pid, "born": birth(self.process.pid) or ""}

    def fell(self) -> float:
        """It ended and should not have. Returns how long to wait before starting it again."""
        now = time.monotonic()
        self.falls = [at for at in self.falls if now - at < WITHIN] + [now]
        wait = (1, 2, 5, 10, 20)[len(self.falls) - 1] if len(self.falls) <= GIVE_UP else 60
        self.not_before = now + wait
        return wait

    def end(self) -> None:
        if self.entry:
            end(self.entry)
        if self.process:
            try:
                self.process.stdin.close()
                self.process.wait(5)
            except (subprocess.TimeoutExpired, OSError):
                pass


def supervise() -> int:
    """Runs until NEXUS is told to stop. `start` has checked everything that somebody could do something about."""
    job, (tool, variables) = bundle(), interpreter()
    me = {"pid": os.getpid(), "born": birth(os.getpid())}
    free = next((port for port in OLLAMA_PORTS if not taken(port)), None)
    state = {"port": PORT, "supervisor": me, "said": "starting", "children": []}
    if free is None:
        write_state({**state, "said": f"failed: Ports {OLLAMA_PORTS[0]} to {OLLAMA_PORTS[-1]} are all in use."})
        return 1
    ollama = Child("ollama", [find("ollama") or "ollama", "serve"], ROOT, {
        # Without a cap it keeps every prompt it has seen in memory, up to 8 GB of them. Nothing leaves this computer.
        "OLLAMA_HOST": f"127.0.0.1:{free}", "LLAMA_ARG_CACHE_RAM": "0", "OLLAMA_NO_CLOUD": "1", "OLLAMA_MAX_LOADED_MODELS": "1", "OLLAMA_NUM_PARALLEL": "1"}, job)
    nexus = Child("nexus", [tool, "-m", "api.serve", str(PORT)], NEXUS, {
        **variables, "OLLAMA_BASE_URL": f"http://127.0.0.1:{free}", "BROWSER_ORIGIN": f"http://localhost:{PORT}", "LOGS": str(RUN), "PYTHONUNBUFFERED": "1", "ELSEWHERE_SUPERVISED": "1"}, job)
    children = [ollama, nexus]

    def note(said: str) -> None:
        write_state({**state, "said": said, "ollama_port": free, "children": [child.entry for child in children if child.entry]})

    def log(text: str) -> None:
        print(f"{datetime.now().isoformat(timespec='seconds')} {text}", flush=True)

    try:
        for child in children:
            child.start()
        note("starting")
        ready, silent, looked, woken = False, 0, 0.0, 0.0
        began = time.monotonic()
        while True:
            time.sleep(0.1 if not ready else 1)
            now = time.monotonic()
            if (code := nexus.process.poll() if nexus.process else None) is not None:
                nexus.process, silent = None, 0
                if code == STOP:
                    log("asked to stop")
                    return 0
                if code in (RESTART, RESTART_ALL):
                    log("asked to start again")
                    if code == RESTART_ALL:
                        ollama.end()
                        ollama.start()
                    nexus.start()
                    note("starting")
                    ready = False
                    began = now
                    continue
                if not ready and not nexus.falls and code == 1 and now - began < 60 and not read_state().get("was_ready"):
                    note("failed: NEXUS could not start.")
                    return 1
                log(f"NEXUS ended by itself ({code}), starting it again in {nexus.fell()} s")
                note("recovering")
            if ollama.process and ollama.process.poll() is not None:
                ollama.process = None
                log(f"Ollama ended by itself, starting it again in {ollama.fell()} s")
            for child in children:
                if child.process is None and now >= child.not_before:
                    child.start()
                    note("starting" if not ready else "recovering")
            if nexus.process and now - looked > (0.1 if not ready else 15):
                looked = now
                told = answers(f"http://127.0.0.1:{PORT}/alive", 12) if ready or taken(PORT) else None
                if told:
                    silent = 0
                    if told.get("status") == "ok" and (not ready or read_state().get("said") != "ready"):
                        ready = True
                        state["was_ready"] = True
                        note("ready")
                    elif told.get("code") == "archive_closed" and now - woken > 60:
                        woken = now
                        log("the archive is not answering, waking it")
                        log(docker("compose", "up", "-d", "--wait", "archive", timeout=120)[1][-300:])
                elif ready:
                    silent += 1
                    if silent >= 5:  # over a minute without a word, though it is running
                        log("NEXUS is there but does not answer, so it is started again")
                        nexus.end()
    finally:
        for child in reversed(children):
            child.end()
        note("stopped")


# Stopping

def clear_up(state: dict) -> None:
    """Ends whatever is left of a run that did not end as it should, including one of the scripts there were before this."""
    for entry in [state.get("supervisor"), *state.get("children", [])]:
        if ours(entry):
            end(entry)
    old = RUN / "processes.json"
    if WINDOWS and old.is_file():
        try:
            for entry in (lambda found: found if isinstance(found, list) else [found])(json.loads(old.read_text(encoding="utf-8-sig"))):
                began = datetime(1601, 1, 1, tzinfo=timezone.utc) + timedelta(microseconds=int(birth(entry["id"]) or 0) // 10)
                if began.isoformat()[:23] == str(entry["started"])[:23]:
                    end({"pid": entry["id"], "born": birth(entry["id"])})
        except (ValueError, KeyError, TypeError):
            pass
        old.unlink(missing_ok=True)


def stop(quiet: bool = False, archive: bool = True) -> None:
    state = read_state()
    if ours(state.get("supervisor")):
        port = state.get("port", PORT)
        try:  # it finishes what it is saving, and lets go of the model
            request = urllib.request.Request(f"http://127.0.0.1:{port}/system/do/stop", b"", {"content-type": "application/json"}, method="POST")
            urllib.request.build_opener(urllib.request.ProxyHandler({})).open(request, timeout=5).close()
            until = time.monotonic() + 25
            while ours(state["supervisor"]) and time.monotonic() < until:
                time.sleep(0.2)
        except OSError:
            pass
    clear_up(read_state() or state)
    left = [entry for entry in [state.get("supervisor"), *read_state().get("children", [])] if ours(entry)]
    if left:
        raise Trouble(f"Something did not stop: {', '.join(str(entry['pid']) for entry in left)}. Running this again will try again.")
    STATE.unlink(missing_ok=True)
    if quiet:
        return
    say("ELSEWHERE has stopped.")
    if archive and find("docker") and docker("info", timeout=25)[0] and docker("compose", "stop", "archive")[0]:
        say("The archive is closed. Nothing in it was changed.")


def status() -> bool:
    state = read_state()
    if not ours(state.get("supervisor")):
        say("ELSEWHERE is not running.")
        return False
    say(f"ELSEWHERE is {state['said']}, at http://localhost:{state['port']}")
    for entry in [{"name": "launcher", **state["supervisor"]}, *state.get("children", [])]:
        say(f"  {entry['name']:9} process {entry['pid']}{'' if ours(entry) else ' (not running)'}")
    return True


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(prog="elsewhere", description="The internet of worlds that never existed.")
    parser.add_argument("what", choices=["start", "stop", "status", "doctor", "supervise"], nargs="?", default="start")
    parser.add_argument("--no-window", action="store_true")
    parser.add_argument("--keep-archive", action="store_true", help="leave the database running")
    parser.add_argument("--json", action="store_true")
    asked = parser.parse_args()
    if asked.what == "supervise":
        return supervise()
    if asked.what == "doctor":
        found = doctor()
        if asked.json:
            print(json.dumps(found, indent=1))
        else:
            for one in found:
                say(f"{'ok     ' if one['ok'] else 'MISSING' if one['needed'] else 'note   '}  {one['what']}: {one['said']}")
                if one["advice"]:
                    say(f"           {one['advice']}")
        return int(any(one["needed"] and not one["ok"] for one in found))
    print("\nELSEWHERE\n", flush=True)
    try:
        if asked.what == "start":
            start(not asked.no_window)
        elif asked.what == "stop":
            stop(archive=not asked.keep_archive)
        else:
            return 0 if status() else 3
    except Trouble as trouble:
        print(f"\n  {trouble}\n", flush=True)
        return 1
    except KeyboardInterrupt:
        return 130
    print(flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
