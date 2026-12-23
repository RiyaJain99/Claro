"""Test setup: a throwaway SQLite DB, the offline embedder, no LLM key, demo sign-in."""
import os
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="claro_test_")
os.environ["CLARO_SKIP_DOTENV"] = "1"     # never read backend/app/.env (your real keys and database)
# TEST_DATABASE_URL runs the suite on Postgres instead, e.g. postgresql://claro@localhost:55432/claro_test
os.environ["DATABASE_URL"] = os.environ.get("TEST_DATABASE_URL") or f"sqlite:///{_tmp}/test.db"
os.environ["EMBEDDING_BACKEND"] = "hashing"
os.environ["SECRET_KEY"] = "test-secret-key"
os.environ.pop("GROQ_API_KEY", None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402


def new_demo_client():
    """A browser with its own private demo account (its own session cookie)."""
    from fastapi.testclient import TestClient
    from app.main import app
    c = TestClient(app)
    c.__enter__()
    r = c.get("/auth/demo", follow_redirects=False)
    assert r.status_code == 303, r.text
    return c


@pytest.fixture(scope="session")
def client():
    c = new_demo_client()
    from app.database import SessionLocal, User
    db = SessionLocal()
    c.user_id = db.query(User).filter(User.is_demo.is_(True)).order_by(User.id.desc()).first().id
    db.close()
    yield c
    c.__exit__(None, None, None)


@pytest.fixture()
def user_db(client):
    """A database session acting as the test client's user (for calling search code directly)."""
    from app.database import SessionLocal
    db = SessionLocal()
    db.info["user_id"] = client.user_id
    yield db
    db.close()


@pytest.fixture(scope="session")
def synced(client):
    r = client.post("/rag/sync")
    assert r.status_code == 200, r.text
    return r.json()
