import os
import tempfile

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

os.environ["ALSO_KNOWN_AS"] = '["testserver"]'  # what the test client calls NEXUS
os.environ["BACKUPS"] = tempfile.mkdtemp(prefix="elsewhere-test-shelf-")  # never the folder with real ones

from services import resources  # noqa: E402
from services.archive import Archive  # noqa: E402
from services.settings import settings  # noqa: E402

# Another TEST_SLOT is another database, so that parts of the tests can run at the same time.
NAME = "elsewhere_test" + os.environ.get("TEST_SLOT", "")


@pytest.fixture(autouse=True)
def plenty_of_memory(monkeypatch):
    """So that tests do not depend on what else this computer is doing."""
    monkeypatch.setattr(resources, "read_memory", lambda: resources.Memory(16000, 9000, 20000))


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
        db.execute("TRUNCATE universes, model_calls, signals, multiverse, mysteries CASCADE")
    archive.load_handcrafted()
    yield archive
    archive.close()
