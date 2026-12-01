"""Import/ASGI wiring checks (no engine required)."""

from __future__ import annotations

from fastapi.testclient import TestClient


def test_combined_socketio_asgi_app_serves_rest():
    from ct_arena.main import app

    client = TestClient(app)
    response = client.get("/healthz")
    assert response.status_code == 200
    assert response.json()["protocol"] == "ct-ui/1"


def test_engine_missing_is_reported_not_crashed():
    from ct_arena.engine import engine_info

    info = engine_info()
    assert {"available", "version"} <= info.keys()
