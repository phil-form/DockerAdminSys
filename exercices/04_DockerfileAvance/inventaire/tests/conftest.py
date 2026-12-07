import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client(tmp_path, monkeypatch):
    # Base SQLite temporaire, propre à chaque test
    monkeypatch.setenv("DB_PATH", str(tmp_path / "test.db"))
    from app.db import init_db
    from app.main import app

    init_db(seed=True)
    return TestClient(app)
