"""NEXUS: the HTTP surface."""
import json
import logging
import threading
from contextlib import asynccontextmanager
from typing import Literal

import psycopg
from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from psycopg_pool import PoolClosed
from pydantic import BaseModel, Field

from api import system
from api.guard import Guard, policy
from engines.anomaly.engine import Anomaly
from engines.chronos.engine import Chronos
from engines.chronos.simulate import EDITION
from engines.echo.engine import Echo, Nobody
from engines.genesis.engine import Genesis, Silent
from engines.echo.post import Post
from engines.oracle.engine import Oracle
from engines.weaver.desk import Desk
from engines.weaver.engine import Weaver
from services.address import BadAddress, normalize
from services import instruments
from services.archive import Archive
from services.fake_model import FakeModel
from services.llm import Cancelled, Model, ModelProblem, create_model
from services.meaning import meaning
from services.resources import Keeper
from services.settings import Settings, settings as default_settings

log = logging.getLogger("uvicorn.error")

STATUS = {"no_credentials": 503, "offline": 503, "model_missing": 503, "out_of_memory": 503, "busy": 503,
          "timeout": 504, "spend_cap": 429}


PAGE_FIELDS = ("address", "title", "site_name", "css", "html", "created_at", "edition")


class Visit(BaseModel):
    address: str
    source: str | None = None


class Edition(BaseModel):
    address: str
    edition: int  # to replace, or to show


class Question(BaseModel):
    query: str = Field(min_length=1, max_length=200, pattern=r"\S")


class Introduction(BaseModel):
    """Who to write to: somebody a page names, or without a name whoever answers for its site."""

    address: str
    name: str | None = Field(None, max_length=90)


class Winding(BaseModel):
    """What to do with a universe's clock. Whatever is left out stays as it is."""

    running: bool | None = None
    pace: float | None = Field(None, gt=0, le=365)
    skip: int = Field(0, ge=0, le=3650)  # days to let pass at once


class Trace(BaseModel):
    mystery: int
    n: int


class Conclusion(BaseModel):
    mystery: int
    answer: str = Field(max_length=200)


class Notes(BaseModel):
    text: str = Field(max_length=20000)


class Bookmark(BaseModel):
    address: str = Field(min_length=1, max_length=300)
    kept: bool = True


class Letter(BaseModel):
    """Without text, it asks again for an answer that did not come."""

    text: str = Field("", max_length=1500)
    signed: str = Field("", max_length=60)


class Search(BaseModel):
    """Both may be empty: then anywhere will do."""

    wish: str = Field("", max_length=500)
    universe_id: str | None = Field(None, pattern=r"^U-[0-9]{5}$")


def create_app(settings: Settings = default_settings, model: Model | None = None) -> FastAPI:
    archive = Archive(settings.database_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        instruments.listen()
        archive.open(before_change=lambda: app.state.shelf.make(automatic=True))
        chosen = model or (FakeModel() if settings.nexus_fake_model else create_model(settings, archive))
        app.state.model = chosen
        app.state.desk = Desk(Weaver(archive, chosen, settings.page_format), settings.visit_wait_seconds,
                              settings.prefetch_pages, settings.prefetch_delay_seconds)
        app.state.chronos = Chronos(archive, chosen, settings.chronos_pace, edition=EDITION)
        app.state.anomaly = Anomaly(archive, chosen, meaning(), settings.multiverse_seed)

        def found(universe: dict) -> None:
            """A universe has come into being. It is there whatever becomes of the rest, which can be made up for."""
            for begin in (app.state.chronos.begin, app.state.anomaly.join):
                try:
                    begin(universe)
                except Exception:
                    log.exception("%s was found, but not everything about it is as it should be", universe["id"])

        app.state.genesis = Genesis(archive, chosen, app.state.desk.turn, found, app.state.anomaly.is_hidden)
        app.state.genesis.resume()
        app.state.oracle = Oracle(archive, chosen, meaning())
        app.state.echo = Echo(archive, chosen, meaning(), app.state.anomaly.beside, app.state.anomaly.also)
        app.state.post = Post(app.state.echo, app.state.desk.turn)
        app.state.keeper = Keeper(app.state.desk, chosen, settings.memory_tight_mb)
        app.state.kept.read()
        app.state.kept.apply(app.state)
        app.state.keeper.start()
        threading.Thread(target=app.state.shelf.when_due, daemon=True).start()
        yield
        app.state.genesis.close()
        app.state.keeper.close()
        app.state.desk.close()
        chosen.unload()
        archive.close()

    app = FastAPI(title="NEXUS", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=[settings.browser_origin],
                       allow_methods=["GET", "POST"], allow_headers=["content-type"])
    interface = settings.interface
    app.add_middleware(Guard, origin=settings.browser_origin, hosts=settings.also_known_as, csp=policy(interface) if interface.is_dir() else "",
                       large=(system.BRING_IN,), large_bytes=system.LARGEST_PARCEL)
    system.install(app, archive, settings)

    @app.exception_handler(ModelProblem)
    def model_problem(_: Request, problem: ModelProblem):
        return JSONResponse({"code": problem.code, "message": str(problem)}, STATUS.get(problem.code, 502))

    @app.exception_handler(BadAddress)
    def bad_address(_: Request, problem: BadAddress):
        return JSONResponse({"code": "bad_address", "message": str(problem)}, 400)

    @app.exception_handler(Cancelled)
    def cancelled(_: Request, __: Cancelled):
        return JSONResponse({"code": "cancelled", "message": "It was let go."}, 409)

    @app.exception_handler(psycopg.OperationalError)
    @app.exception_handler(PoolClosed)
    def no_archive(_: Request, __: Exception):
        return JSONResponse({"code": "archive_closed", "message": "The archive is not answering. It may be starting up."}, 503)

    def stored(universe_id: str) -> dict:
        """As it was found."""
        universe = archive.universe(universe_id.upper())
        if not universe:
            raise HTTPException(404, "No such reality")
        return universe

    def known(universe_id: str) -> dict:
        """As it is today."""
        return app.state.chronos.now(stored(universe_id))  # whatever has happened since somebody last looked happens here

    @app.get("/alive")
    def alive():
        """Whether what has been found can be read, which needs the archive and nothing else."""
        archive.spent_today()
        return {"status": "ok"}

    @app.get("/health")
    def health():
        archive.spent_today()
        # Saved pages open without a model, so a missing one is reported but is not a failure.
        return {"status": "ok", "model": app.state.model.status(),
                "memory": app.state.keeper.status()}

    @app.get("/universes")
    def universes():
        return archive.universes()

    # Signals: universes being looked for. They take about a minute, so ask how one is doing.

    def heard(signal_id: int) -> dict:
        signal = archive.signal(signal_id)
        if not signal:
            raise HTTPException(404, "No such signal")
        return app.state.genesis.view(signal)

    @app.post("/signals", status_code=202)
    def seek(search: Search):
        wish = search.wish
        if search.universe_id and (hidden := app.state.anomaly.tune(search.universe_id)) and not archive.universe(search.universe_id):
            answers, wish = hidden
            if not answers:
                return JSONResponse({"code": "silent", "message": wish}, 404)
        try:
            return app.state.genesis.view(app.state.genesis.seek(wish, search.universe_id))
        except Silent:
            return JSONResponse({"code": "silent", "message": f"Nothing answers at {search.universe_id}."}, 404)

    @app.get("/signals")
    def signals():
        return [app.state.genesis.view(signal) for signal in archive.signals_seeking()]

    @app.get("/signals/{signal_id}")
    def signal(signal_id: int):
        return heard(signal_id)

    @app.post("/signals/{signal_id}/release")
    def release(signal_id: int):
        app.state.genesis.release(signal_id)
        return heard(signal_id)

    # Goes on with a signal that was lost, from what had come through.
    @app.post("/signals/{signal_id}/again", status_code=202)
    def again(signal_id: int):
        try:
            return app.state.genesis.view(app.state.genesis.again(signal_id))
        except Silent:
            return JSONResponse({"code": "silent", "message": "There is nothing left of that signal."}, 404)

    @app.get("/universes/{universe_id}")
    def universe(universe_id: str):
        found = known(universe_id)
        fields = ("id", "name", "tagline", "year", "stability", "entry_address")
        return {**{key: found[key] for key in fields}, "identity": found["genesis"].get("identity"), "sites": archive.sites(found["id"])}

    @app.get("/universes/{universe_id}/history")
    def history(universe_id: str):
        return archive.history(known(universe_id)["id"])

    def seen(universe: dict, page: dict) -> dict:
        """A page as a visitor sees it, which may have something on it that is not part of it."""
        return {**{key: page[key] for key in PAGE_FIELDS}, "html": app.state.anomaly.lay_over(universe, page["address"], page["html"])}

    # A page that is still being written answers 202 with its progress. Ask again to keep
    # waiting. It gets finished and saved even if the reader leaves.
    @app.post("/universes/{universe_id}/visit")
    def visit(universe_id: str, body: Visit):
        source = normalize(body.source) if body.source else None
        found = known(universe_id)
        result = app.state.desk.visit(found, normalize(body.address), source)
        if isinstance(result, dict):
            return JSONResponse({"writing": result}, 202)
        page, discovered = result
        app.state.desk.look_ahead(found, page)
        return {**seen(found, page), "discovered": discovered, **app.state.chronos.since(found, page)}

    # Nobody wants it any more. `address` may also be a search, as `?` and its words.
    @app.post("/universes/{universe_id}/abandon")
    def abandon(universe_id: str, body: Bookmark):
        return {"abandoned": app.state.desk.abandon(universe_id.upper(), body.address)}

    @app.get("/universes/{universe_id}/bookmarks")
    def bookmarks(universe_id: str):
        return archive.bookmarks(stored(universe_id)["id"])

    @app.post("/universes/{universe_id}/bookmarks")
    def bookmark(universe_id: str, body: Bookmark):
        address = normalize(body.address)
        page = archive.page(stored(universe_id)["id"], address)
        archive.bookmark(universe_id.upper(), address, page["title"] if page else address, body.kept)
        return archive.bookmarks(universe_id.upper())

    @app.get("/universes/{universe_id}/suggestions")
    def suggestions(universe_id: str, typed: str = Query("", max_length=200)):
        return archive.suggestions(stored(universe_id)["id"], typed)

    # The reader seems about to open this. Nothing is promised.
    @app.post("/universes/{universe_id}/expect", status_code=202)
    def expect(universe_id: str, body: Visit):
        app.state.desk.expect(known(universe_id), normalize(body.address),
                              normalize(body.source) if body.source else None)

    # Between universes. Only what a visitor has found is ever told, and nobody has to look for any of it.

    @app.get("/multiverse")
    def atlas():
        return app.state.anomaly.atlas()

    @app.get("/multiverse/route")
    def route(a: str, b: str):
        return {"way": app.state.anomaly.route(a.upper(), b.upper())}

    # Lets a sealed universe be reached from others. It cannot be sealed again, as others may lie beside it by then.
    @app.post("/universes/{universe_id}/unseal")
    def unseal(universe_id: str):
        app.state.anomaly.join(stored(universe_id))
        return app.state.anomaly.atlas()

    @app.post("/universes/{universe_id}/listen")
    def listen(universe_id: str):
        return {"heard": app.state.anomaly.listen(known(universe_id))}

    @app.get("/journal")
    def journal():
        return app.state.anomaly.journal()

    # Something seen on a page or in a search is put into the journal.
    @app.post("/journal/keep")
    def keep(body: Trace):
        row = next((one for one in app.state.anomaly.between.within_reach() if (one["mystery"], one["n"]) == (body.mystery, body.n)), None)
        if not row or row["channel"] in ("page", "letter") and not archive.page(row["universe_id"], row["host"]):
            return {"kept": False}
        return {"kept": app.state.anomaly.keep(known(row["universe_id"]), body.mystery, body.n)}

    @app.post("/journal/conclude")
    def conclude(body: Conclusion):
        return {"ink": app.state.anomaly.conclude(body.mystery, body.answer)}

    @app.post("/journal/notes")
    def notes(body: Notes):
        return {"notes": app.state.anomaly.between.notes(body.text)}

    # Has the model tell of an artifact, once. The puzzle has no part in it and does not wait for it.
    @app.post("/journal/{number}/tell")
    def tell(number: int):
        if not app.state.anomaly.may_dress(number):
            return {"told": False}
        result = app.state.desk.tell(number, lambda: {"told": app.state.anomaly.dress(number)})
        return JSONResponse({"writing": result}, 202) if "stage" in result else result

    # Time. A universe without a clock stands still until somebody winds it.

    @app.get("/universes/{universe_id}/time")
    def time(universe_id: str):
        return app.state.chronos.time(stored(universe_id))

    # The visitor is here now, so whatever they missed has been told.
    @app.post("/universes/{universe_id}/time/arrive")
    def arrive(universe_id: str):
        return app.state.chronos.time(stored(universe_id), arrive=True)

    @app.post("/universes/{universe_id}/time")
    def wind(universe_id: str, body: Winding):
        universe = stored(universe_id)
        app.state.chronos.set(universe, body.running, body.pace, body.skip)
        return app.state.chronos.time(universe)

    @app.get("/universes/{universe_id}/chronicle")
    def chronicle(universe_id: str, before: int | None = None,
                  domain: Literal["economy", "politics", "culture", "technology", "environment"] | None = None):
        found = known(universe_id)
        keeper = app.state.keeper
        handy = keeper.level == "calm" or (keeper.level == "tight" and keeper.loaded)
        return {**app.state.chronos.chronicle(stored(universe_id), before, domain),
                "further": ("now" if handy else "offer") if app.state.chronos.may_imagine(found) else "never"}

    # Has the model imagine one development. `event` is null if nothing it came up with could be true.
    @app.post("/universes/{universe_id}/chronicle/further")
    def imagined(universe_id: str):
        found = known(universe_id)
        result = app.state.desk.imagine(found, lambda: {"event": app.state.chronos.imagine(found)})
        return JSONResponse({"writing": result}, 202) if "stage" in result else {"found": bool(result["event"])}

    # Searching. The first answer never waits for a model. `reach` says whether ORACLE should look
    # further by itself ("now"), only if the reader wants it to ("offer"), or not again ("done").

    def answered(result: dict) -> dict:
        keeper = app.state.keeper
        handy = keeper.level == "calm" or (keeper.level == "tight" and keeper.loaded)
        reach = ("never" if not result.pop("can_reach") else "done" if result["reached"] else
                 "now" if result["thin"] and handy else "offer")
        return {**{key: result[key] for key in ("query", "also", "results", "seconds", "indexing")}, "reach": reach}

    @app.post("/universes/{universe_id}/search")
    def search(universe_id: str, body: Question):
        found = known(universe_id)
        return {**answered(app.state.oracle.search(found, body.query)), "strays": app.state.anomaly.strays(found["id"], body.query)}

    @app.post("/universes/{universe_id}/search/further")
    def further(universe_id: str, body: Question):
        found = known(universe_id)
        result = app.state.desk.reach(found, body.query, lambda: app.state.oracle.reach(found, body.query))
        return JSONResponse({"writing": result}, 202) if "stage" in result else {
            **answered(result), "strays": app.state.anomaly.strays(found["id"], body.query)}

    @app.get("/universes/{universe_id}/searches")
    def searches(universe_id: str):
        return archive.searches(known(universe_id)["id"])

    def existing(universe_id: str, address: str) -> dict:
        page = archive.page(known(universe_id)["id"], normalize(address))
        if not page:
            raise HTTPException(404, "Nobody has opened that page yet")
        return page

    @app.get("/universes/{universe_id}/editions")
    def editions(universe_id: str, address: str):
        return archive.editions(existing(universe_id, address)["id"])

    # People. Who a page leads to, then somebody in particular, then writing to them.

    @app.exception_handler(Nobody)
    def nobody(_: Request, problem: Nobody):
        return JSONResponse({"code": "nobody", "message": str(problem)}, 404)

    @app.get("/universes/{universe_id}/people")
    def people(universe_id: str, address: str):
        return app.state.echo.around(known(universe_id), existing(universe_id, address))

    @app.get("/universes/{universe_id}/inhabitants")
    def inhabitants(universe_id: str):
        return [{**app.state.echo.view(person), "last_at": person["last_at"], "unanswered": bool(person["unanswered"])}
                for person in archive.inhabitants(known(universe_id)["id"])]

    @app.post("/universes/{universe_id}/inhabitants")
    def meet(universe_id: str, body: Introduction):
        found, page = known(universe_id), existing(universe_id, body.address)
        result = app.state.desk.meet(found, body.name or page["address"].partition("/")[0],
                                     lambda: app.state.echo.meet(found, page, body.name))
        return JSONResponse({"writing": result}, 202) if "stage" in result else result

    def met(universe_id: str, person_id: int) -> dict:
        person = archive.inhabitant(known(universe_id)["id"], person_id)
        if not person:
            raise Nobody("Nobody here has met them.")
        return person

    @app.get("/universes/{universe_id}/inhabitants/{person_id}")
    def correspondence(universe_id: str, person_id: int):
        person = met(universe_id, person_id)
        return {**app.state.echo.view(person), "messages": archive.messages(person["universe_id"], person_id)}

    # One JSON object a line: {"kept": message}, then {"waiting": true} now and then, {"piece": text} for
    # every sentence, and {"done": message} or {"problem": {...}}. What was written is kept even if nobody listens.
    @app.post("/universes/{universe_id}/inhabitants/{person_id}/messages")
    def write(universe_id: str, person_id: int, body: Letter):
        person = met(universe_id, person_id)
        lines = app.state.post.send(known(universe_id), person, body.text.strip(), body.signed.strip())
        return StreamingResponse((json.dumps(line, default=str) + "\n" for line in lines), media_type="application/x-ndjson")

    # Writes a new edition of `address`, unless `edition` has already been replaced.
    @app.post("/universes/{universe_id}/editions")
    def rewrite(universe_id: str, body: Edition):
        existing(universe_id, body.address)
        result = app.state.desk.rewrite(known(universe_id), normalize(body.address), body.edition)
        if "stage" in result:
            return JSONResponse({"writing": result}, 202)
        return seen(known(universe_id), result)

    @app.post("/universes/{universe_id}/editions/show")
    def show(universe_id: str, body: Edition):
        page = existing(universe_id, body.address)
        if not archive.show_edition(page["universe_id"], page["id"], body.edition):
            raise HTTPException(404, "There is no such edition")
        return seen(known(universe_id), existing(universe_id, body.address))

    # Last, so that nothing above is hidden by it. Without it, as in development, NEXUS is only an API.
    if interface.is_dir():
        app.mount("/", StaticFiles(directory=interface, html=True))
    return app


app = create_app()
