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


def test_play_page_and_root_redirect():
    from ct_arena.api import WEB_DIST_DIR
    from ct_arena.main import app

    client = TestClient(app)
    root = client.get("/", follow_redirects=False)
    assert root.status_code in (302, 307)
    assert root.headers["location"] == "/play"

    page = client.get("/play")
    assert page.status_code == 200
    assert "text/html" in page.headers["content-type"]
    if (WEB_DIST_DIR / "index.html").exists():
        assert "CT Arena" in page.text
        assert '<div id="app"></div>' in page.text
    else:
        assert "ct-arena" in page.text

    font = client.get("/static/fonts/barlow-condensed-600.woff2")
    assert font.status_code == 200
    assert font.content[:4] == b"wOF2"
