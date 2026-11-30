import os

from fastapi.testclient import TestClient


def test_health_without_db(tmp_path, monkeypatch):
    monkeypatch.setenv("GMAT_DB", str(tmp_path / "test.db"))
    import importlib

    import server.config
    import server.main

    importlib.reload(server.config)
    importlib.reload(server.main)
    r = TestClient(server.main.app).get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"
    assert r.json()["db"] is False
