import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from services.archive import Archive
from services.settings import settings

NAME = "elsewhere_test"


@pytest.fixture(scope="session")
def database_url():
    """A throwaway database, never the one that holds real universes."""
    with psycopg.connect(settings.database_url, autocommit=True) as db:
        db.execute(f"DROP DATABASE IF EXISTS {NAME} WITH (FORCE)")
        db.execute(f"CREATE DATABASE {NAME}")
    return make_conninfo(settings.database_url, dbname=NAME)


@pytest.fixture
def archive(database_url):
    archive = Archive(database_url)
    archive.open()
    with archive.pool.connection() as db:
        db.execute("TRUNCATE universes, model_calls CASCADE")
    archive.load_handcrafted()
    yield archive
    archive.close()
