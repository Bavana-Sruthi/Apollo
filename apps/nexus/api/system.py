"""The back of the instrument: settings, what is going on, backups, and starting over."""
import shutil
import tempfile
import threading
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field
from starlette.background import BackgroundTask

from services import instruments, safekeeping
from services.archive import Archive
from services.llm import ModelProblem
from services.preferences import Kept, Preferences
from services.safekeeping import APP, Conflict, Shelf, Unusable
from services.settings import Settings

BRING_IN = "/archive/import"
LARGEST_PARCEL = 128 << 20
# How NEXUS tells the launcher what it wants when it ends.
LEAVE = {"restart": 75, "stop": 76, "restart-everything": 77}


class Named(BaseModel):
    name: str = Field(max_length=200)


class Certain(Named):
    """For what cannot be taken back lightly. The interface has to send the name of the thing once more."""

    confirm: str = Field(max_length=200)

    def check(self) -> None:
        if self.confirm != self.name:
            raise HTTPException(400, "That has to be confirmed.")


class Fetching:
    """One download of a model, which somebody has asked for."""

    def __init__(self):
        self.lock, self.stop = threading.Lock(), threading.Event()
        self.now: dict | None = None

    def begin(self, provider, model: str) -> None:
        with self.lock:
            if self.now and self.now["state"] == "running":
                raise HTTPException(409, f"{self.now['model']} is being fetched already.")
            self.stop.clear()
            self.now = {"model": model, "state": "running", "status": "", "done_bytes": 0, "total_bytes": 0, "problem": None}
        threading.Thread(target=self._run, args=(provider, model), daemon=True).start()

    def _run(self, provider, model: str) -> None:
        layers: dict[str, tuple[int, int]] = {}

        def hear(status: str, done: int, total: int) -> None:
            if total:
                layers[status] = done, total
            self.now = {**self.now, "status": status, "done_bytes": sum(d for d, _ in layers.values()), "total_bytes": sum(t for _, t in layers.values())}

        try:
            provider.pull(model, hear, self.stop)
            self.now = {**self.now, "state": "stopped" if self.stop.is_set() else "done"}
        except ModelProblem as problem:
            self.now = {**self.now, "state": "failed", "problem": str(problem)}
        except Exception:
            self.now = {**self.now, "state": "failed", "problem": "The download stopped."}
            raise


def install(app: FastAPI, archive: Archive, settings: Settings) -> None:
    kept, shelf, fetching = Kept(archive, settings), Shelf(archive, settings.backups), Fetching()
    app.state.kept, app.state.shelf, app.state.leave = kept, shelf, None  # `leave` is given by api.serve, if that is what runs this

    @app.exception_handler(Unusable)
    def unusable(_: Request, problem: Unusable):
        return JSONResponse({"code": "conflict" if isinstance(problem, Conflict) else "unusable", "message": str(problem)}, 409 if isinstance(problem, Conflict) else 422)

    def provider():
        found = getattr(app.state.model, "provider", None)
        return found if hasattr(found, "pull") else None

    @app.get("/system")
    def system():
        local, computer = provider(), instruments.computer(settings.backups.parent if settings.backups.parent.is_dir() else Path.cwd())
        return {"version": APP, "supervised": app.state.leave is not None, "computer": computer, "advice": instruments.advise(computer),
                "nexus": {"memory_mb": instruments.own_memory(), "up_seconds": round(instruments.time.time() - instruments.STARTED)},
                "archive": archive.size(), "model": {**app.state.model.status(), **(local.detail() if local else {})}, "memory": app.state.keeper.status(),
                "fetching": fetching.now, "settings": kept.effective(), "changed": sorted(kept.now.model_dump(exclude_none=True)), "busy": app.state.desk.waiting > 0}

    @app.post("/system/settings")
    def change(wanted: Preferences):
        kept.change(wanted)
        kept.apply(app.state)
        return kept.effective()

    @app.get("/system/log")
    def lines():
        return {"lines": list(instruments.recent.lines), "folder": str(settings.logs) if settings.logs.is_dir() else None}

    @app.post("/system/model/fetch", status_code=202)
    def fetch(wanted: Preferences):
        if not (local := provider()) or not wanted.model:
            raise HTTPException(400, "There is nothing to fetch.")
        if wanted.model.endswith(("-cloud", ":cloud")):
            raise HTTPException(400, "That one does not run on this computer.")
        fetching.begin(local, wanted.model)
        return fetching.now

    @app.post("/system/model/fetch/stop")
    def stop_fetching():
        fetching.stop.set()
        return {"stopping": True}

    @app.post("/system/do/{what}", status_code=202)
    def act(what: Literal["unload", "recover", "restart", "restart-everything", "stop"]):
        if what in ("unload", "recover"):
            local = provider()
            # Not while somebody waits for a page.
            done = app.state.desk.while_idle(local.recover if local and what == "recover" else app.state.model.unload)
            return {"done": done}
        if not app.state.leave:
            raise HTTPException(409, "ELSEWHERE was not started by its launcher, so it cannot do that by itself.")
        app.state.leave(LEAVE[what])
        return {"done": True}

    # The archive as a whole

    @app.get("/archive")
    def holdings():
        try:
            aside = safekeeping.set_aside(archive)
        except Exception:  # a database account that may not look beside its own
            aside = []
        return {**archive.size(), "folder": str(settings.backups), "backups": shelf.list(), "set_aside": aside}

    @app.post("/archive/backup")
    def back_up():
        return shelf.make()

    @app.post("/archive/check")
    def check(body: Named):
        with safekeeping.Parcel(shelf.path(body.name), "archive") as parcel:
            manifest = parcel.check()
        return {"made_at": manifest["made_at"], "made_by": manifest["made_by"], "universes": manifest["tables"]["universes"]["rows"], "pages": manifest["tables"]["pages"]["rows"]}

    @app.post("/archive/restore")
    def restore(body: Certain):
        body.check()
        path = shelf.path(body.name)
        app.state.genesis.close()
        with app.state.desk.turn():  # whatever is being written is finished first, and nothing begins meanwhile
            try:
                done = safekeeping.restore(archive, path)
            finally:
                app.state.genesis.resume()
        return done

    @app.post("/archive/backups/remove")
    def remove(body: Certain):
        body.check()
        shelf.remove(body.name)
        return {"removed": body.name}

    @app.post("/archive/set-aside/remove")
    def remove_aside(body: Certain):
        body.check()
        if not safekeeping.discard(archive, body.name):
            raise HTTPException(404, "There is no such archive.")
        return {"removed": body.name}

    @app.post("/archive/drafts/clear")
    def clear():
        return {"removed": archive.clear_drafts()}

    @app.get("/universes/{universe_id}/export")
    def export(universe_id: str):
        folder = Path(tempfile.mkdtemp(prefix="elsewhere-"))
        try:
            safekeeping.export(archive, universe_id.upper(), folder / "x.elsewhere")
        except BaseException:
            shutil.rmtree(folder, ignore_errors=True)
            raise
        return FileResponse(folder / "x.elsewhere", media_type="application/octet-stream", filename=f"{universe_id.upper()}.elsewhere",
                            background=BackgroundTask(shutil.rmtree, folder, ignore_errors=True))

    @app.post(BRING_IN)
    async def bring_in(request: Request):
        from starlette.concurrency import run_in_threadpool

        with tempfile.TemporaryDirectory(prefix="elsewhere-") as folder:
            path = Path(folder) / "x.elsewhere"
            with open(path, "wb") as file:
                async for piece in request.stream():
                    file.write(piece)
            return await run_in_threadpool(safekeeping.bring_in, archive, path, app.state.anomaly.is_hidden)
