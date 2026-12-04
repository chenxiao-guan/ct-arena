"""Card art proxy: cache behaviour and the ``/api/v1/card-images`` route."""

from __future__ import annotations

import urllib.error
from pathlib import Path

import pytest
from ct_arena import images
from ct_arena.agents import default_registry
from ct_arena.api import create_app
from ct_arena.settings import Settings
from fastapi.testclient import TestClient

from tests.fakes import FakeGame

PIKACHU_ID = 7
PIKACHU_SOURCE = "https://assets.tcgdex.net/en/sv/sv04.5/018"
WEBP = b"RIFF\x00\x00\x00\x00WEBP"


@pytest.fixture()
def catalog(monkeypatch):
    """Card lookup without importing the native engine."""
    cards = {PIKACHU_ID: {"id": PIKACHU_ID, "name": "Pikachu", "image_source": PIKACHU_SOURCE}}
    monkeypatch.setattr(images, "card_by_id", lambda: cards)
    monkeypatch.setattr(images, "image_map", lambda: {})
    return cards


@pytest.fixture()
def downloads(monkeypatch):
    """Record ``_download`` calls and serve a tiny in-memory image."""
    calls: list[str] = []

    def fake_download(url: str) -> bytes:
        calls.append(url)
        return WEBP

    monkeypatch.setattr(images, "_download", fake_download)
    return calls


def test_source_url_variants(catalog):
    assert images.source_url(PIKACHU_ID, "low") == f"{PIKACHU_SOURCE}/low.webp"
    assert images.source_url(PIKACHU_ID, "high") == f"{PIKACHU_SOURCE}/high.webp"
    assert images.source_url(999, "low") is None
    with pytest.raises(ValueError):
        images.source_url(PIKACHU_ID, "original")


def test_cache_path_is_readable(tmp_path):
    path = images.cache_path(tmp_path, f"{PIKACHU_SOURCE}/low.webp")
    assert path == tmp_path / "en_sv_sv04.5_018_low.webp"


def test_load_downloads_once_then_serves_from_cache(tmp_path, catalog, downloads):
    first = images.load(PIKACHU_ID, "low", tmp_path)
    assert first is not None
    assert first.read_bytes() == WEBP
    assert downloads == [f"{PIKACHU_SOURCE}/low.webp"]

    second = images.load(PIKACHU_ID, "low", tmp_path)
    assert second == first
    assert downloads == [f"{PIKACHU_SOURCE}/low.webp"], "cache hit must not re-download"

    assert images.load(PIKACHU_ID, "high", tmp_path) is not None
    assert len(downloads) == 2


def test_load_returns_none_on_upstream_failure(tmp_path, catalog, monkeypatch):
    def boom(url: str) -> bytes:
        raise urllib.error.URLError("blocked")

    monkeypatch.setattr(images, "_download", boom)
    assert images.load(PIKACHU_ID, "low", tmp_path) is None
    assert list(tmp_path.glob("*.webp")) == []


def test_load_returns_none_without_public_art(tmp_path, catalog, downloads):
    assert images.load(999, "low", tmp_path) is None
    assert downloads == []


def test_clear_cache_removes_downloads(tmp_path, catalog, downloads):
    assert images.load(PIKACHU_ID, "low", tmp_path) is not None
    assert images.clear_cache(tmp_path) == 1
    assert list(Path(tmp_path).glob("*.webp")) == []


def _client(tmp_path: Path, *, image_proxy: bool = True) -> TestClient:
    app = create_app(
        Settings(image_proxy=image_proxy, image_cache_dir=str(tmp_path)),
        game_factory=FakeGame,
        agents=default_registry(),
    )
    return TestClient(app)


def test_image_route_serves_and_caches(tmp_path, catalog, downloads):
    with _client(tmp_path) as client:
        response = client.get(f"/api/v1/card-images/{PIKACHU_ID}?size=low")
        assert response.status_code == 200
        assert response.headers["content-type"] == "image/webp"
        assert response.headers["cache-control"].startswith("public")
        assert response.content == WEBP

        cached = client.get(f"/api/v1/card-images/{PIKACHU_ID}?size=high")
        assert cached.status_code == 200
    assert len(downloads) == 2


def test_image_route_404_for_unavailable_art(tmp_path, catalog, downloads):
    with _client(tmp_path) as client:
        response = client.get("/api/v1/card-images/999?size=low")
    assert response.status_code == 404
    assert response.json()["detail"] == "card image unavailable"


def test_image_route_rejects_unknown_size(tmp_path, catalog, downloads):
    with _client(tmp_path) as client:
        assert client.get(f"/api/v1/card-images/{PIKACHU_ID}?size=huge").status_code == 422


def test_image_route_respects_disabled_proxy(tmp_path, catalog, downloads):
    with _client(tmp_path, image_proxy=False) as client:
        response = client.get(f"/api/v1/card-images/{PIKACHU_ID}")
    assert response.status_code == 404


def test_download_rejects_non_image_payload(catalog, monkeypatch):
    class Response:
        headers = {"content-type": "text/html"}

        def read(self, _limit: int) -> bytes:
            return b"<html></html>"

        def __enter__(self):
            return self

        def __exit__(self, *_exc):
            return False

    monkeypatch.setattr(images.urllib.request, "urlopen", lambda *a, **k: Response())
    with pytest.raises(ValueError):
        images._download("https://assets.tcgdex.net/en/sv/sv01/001/low.webp")


def test_card_catalog_prefers_by_id_override(monkeypatch):
    from ct_arena import cards as cards_mod
    from ct_arena import engine as engine_mod

    cards_mod.card_catalog.cache_clear()
    monkeypatch.setattr(
        cards_mod,
        "image_map",
        lambda: {"Charizard ex": "https://assets.tcgdex.net/en/sv/sv03.5/006"},
    )
    monkeypatch.setattr(
        cards_mod,
        "image_map_by_id",
        lambda: {700: "https://assets.tcgdex.net/en/sv/sv03/125"},
    )
    monkeypatch.setattr(
        engine_mod,
        "card_catalog",
        lambda: [
            {"id": 24, "name": "Charizard ex"},
            {"id": 700, "name": "Charizard ex"},
        ],
    )
    try:
        out = {c["id"]: c for c in cards_mod.card_catalog(proxy=True)}
        assert out[24]["image_source"] == "https://assets.tcgdex.net/en/sv/sv03.5/006"
        assert out[700]["image_source"] == "https://assets.tcgdex.net/en/sv/sv03/125"
    finally:
        cards_mod.card_catalog.cache_clear()
