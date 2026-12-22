"""Test setup: a throwaway SQLite DB, the offline embedder, demo mode, no LLM key."""
import os
import sys
import tempfile
from pathlib import Path

_tmp = tempfile.mkdtemp(prefix="claro_test_")
os.environ["DATABASE_URL"] = f"sqlite:///{_tmp}/test.db"
os.environ["EMBEDDING_BACKEND"] = "hashing"
os.environ.pop("GROQ_API_KEY", None)
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402


@pytest.fixture(scope="session")
def demo_token(tmp_path_factory):
    import app.gmail_service as gs
    token = tmp_path_factory.mktemp("auth") / "token.json"
    token.write_text('{"token": "demo-token", "mock": true}')
    original = gs.TOKEN_FILE
    gs.TOKEN_FILE = token
    yield token
    gs.TOKEN_FILE = original


@pytest.fixture(scope="session")
def client(demo_token):
    from fastapi.testclient import TestClient
    from app.main import app
    with TestClient(app) as c:
        yield c


@pytest.fixture(scope="session")
def synced(client):
    r = client.post("/rag/sync")
    assert r.status_code == 200, r.text
    return r.json()
