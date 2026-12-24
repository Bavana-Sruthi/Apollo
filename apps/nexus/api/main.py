"""NEXUS: the HTTP surface."""
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from engines.weaver.desk import Desk
from engines.weaver.engine import Weaver
from services.address import BadAddress, normalize
from services.archive import Archive
from services.fake_model import FakeModel
from services.llm import Model, ModelProblem, create_model
from services.settings import Settings, settings as default_settings

STATUS = {"no_credentials": 503, "offline": 503, "model_missing": 503, "out_of_memory": 503, "busy": 503,
          "timeout": 504, "spend_cap": 429}


class Visit(BaseModel):
    address: str
    source: str | None = None


def create_app(settings: Settings = default_settings, model: Model | None = None) -> FastAPI:
    archive = Archive(settings.database_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        archive.open()
        chosen = model or (FakeModel() if settings.nexus_fake_model else create_model(settings, archive))
        app.state.model = chosen
        app.state.desk = Desk(Weaver(archive, chosen), settings.visit_wait_seconds)
        yield
        archive.close()

    app = FastAPI(title="NEXUS", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=[settings.browser_origin],
                       allow_methods=["GET", "POST"], allow_headers=["content-type"])

    @app.exception_handler(ModelProblem)
    def model_problem(_: Request, problem: ModelProblem):
        return JSONResponse({"code": problem.code, "message": str(problem)}, STATUS.get(problem.code, 502))

    @app.exception_handler(BadAddress)
    def bad_address(_: Request, problem: BadAddress):
        return JSONResponse({"code": "bad_address", "message": str(problem)}, 400)

    def known(universe_id: str) -> dict:
        universe = archive.universe(universe_id.upper())
        if not universe:
            raise HTTPException(404, "No such reality")
        return universe

    @app.get("/health")
    def health():
        archive.spent_today()
        # Saved pages open without a model, so a missing one is reported but is not a failure.
        return {"status": "ok", "model": app.state.model.status()}

    @app.get("/universes")
    def universes():
        return archive.universes()

    @app.get("/universes/{universe_id}")
    def universe(universe_id: str):
        found = known(universe_id)
        fields = ("id", "name", "tagline", "year", "stability", "entry_address")
        return {**{key: found[key] for key in fields}, "sites": archive.sites(found["id"])}

    @app.get("/universes/{universe_id}/history")
    def history(universe_id: str):
        return archive.history(known(universe_id)["id"])

    # A page that is still being written answers 202 with its progress. Ask again to keep
    # waiting. It gets finished and saved even if the reader leaves.
    @app.post("/universes/{universe_id}/visit")
    def visit(universe_id: str, body: Visit):
        source = normalize(body.source) if body.source else None
        result = app.state.desk.visit(known(universe_id), normalize(body.address), source)
        if isinstance(result, dict):
            return JSONResponse({"writing": result}, 202)
        page, discovered = result
        fields = ("address", "title", "site_name", "css", "html", "created_at")
        return {**{key: page[key] for key in fields}, "discovered": discovered}

    return app


app = create_app()
