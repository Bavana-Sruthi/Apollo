# Build from the repository root: docker compose --profile docker build
FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.9 /uv /bin/
WORKDIR /elsewhere/apps/nexus
COPY apps/nexus/pyproject.toml apps/nexus/uv.lock ./
RUN uv sync --locked --no-dev --no-cache
COPY database /elsewhere/database
COPY universes /elsewhere/universes
COPY apps/nexus .
# The word vectors ORACLE searches by meaning with.
RUN .venv/bin/python -m services.meaning
USER nobody
CMD [".venv/bin/uvicorn", "api.main:app", "--host", "0.0.0.0", "--port", "8000"]
