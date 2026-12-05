"""Every test session runs against its own PostgreSQL database, created and migrated here and dropped afterwards."""
import os
import uuid

os.environ["EMBEDDING_PROVIDER"] = "ollama"
os.environ["POSTGRES_DB"] = f"antibocor_test_{uuid.uuid4().hex[:12]}"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.exc import OperationalError  # noqa: E402

from antibocor.embeddings import OllamaBgeM3  # noqa: E402
OllamaBgeM3.dimension = 64  # deterministic test vectors
from antibocor.api import state  # noqa: E402
from antibocor.api.main import app  # noqa: E402
from antibocor.persistence import db  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def database(tmp_path_factory):
    os.environ["ARTIFACT_DIR"] = str(tmp_path_factory.mktemp("artifacts"))
    try:
        db.create_database()
    except OperationalError:
        pytest.exit("PostgreSQL is not reachable on 127.0.0.1:5433; run ./manage.sh db-up")
    try:
        db.migrate()
        yield
    finally:
        db.engine.dispose()
        db.drop_database()


@pytest.fixture
def clean():
    with db.Session() as session:
        db.truncate(session)
        session.commit()


@pytest.fixture
def client(monkeypatch):
    """The API on a freshly seeded database with the quick scenario active, with Ollama unreachable."""
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:1")
    with db.lock, db.Session() as session:
        state.reset_database(session)
    with TestClient(app) as c:
        yield c
