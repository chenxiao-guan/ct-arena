"""Smoke test against the native engine (skipped when the wheel is absent)."""

from __future__ import annotations

import pytest
from ct_arena.agents import default_registry
from ct_arena.api import create_app
from ct_arena.engine import load_game_factory
from ct_arena.settings import Settings
from fastapi.testclient import TestClient

from tests.contract_utils import validate

pytestmark = pytest.mark.engine


@pytest.fixture(scope="module")
def client():
    pytest.importorskip("ct_engine")
    app = create_app(
        Settings(allow_omniscient=True),
        game_factory=load_game_factory(),
        agents=default_registry(),
    )
    with TestClient(app) as test_client:
        yield test_client


def test_builtin_decks_endpoint(client):
    response = client.get("/api/v1/decks")
    assert response.status_code == 200
    decks = response.json()["decks"]
    assert "fire" in decks
    assert decks["fire"]["size"] == 60


def test_real_engine_match_contract_and_action(client):
    created = client.post(
        "/api/v1/matches",
        json={"p0_deck": "fire", "p1_deck": "water_grass", "seed": 42},
    )
    assert created.status_code == 201, created.text
    snapshot = created.json()
    validate("ui-snapshot", snapshot)
    match_id = snapshot["match_id"]

    acting = snapshot["view"]["acting_player"]
    assert acting in (0, 1)
    legal = snapshot["legal_actions"]
    assert legal, "setup state must offer at least one legal action"

    response = client.post(
        f"/api/v1/matches/{match_id}/actions",
        json={"seat": acting, "action": legal[0]["index"]},
    )
    assert response.status_code == 200, response.text
    advanced = response.json()
    validate("ui-snapshot", advanced)
    assert advanced["seq"] == 1

    events = client.get(f"/api/v1/matches/{match_id}/events?seat={acting}").json()
    validate("event-log", events)
    assert len(events["events"]) == 1

    oracle = client.get(f"/api/v1/matches/{match_id}/oracle?seat=0")
    assert oracle.status_code == 200
    assert "opp_hand" in oracle.json()["view"]


def test_semantic_actions_and_action_space(client):
    created = client.post(
        "/api/v1/matches",
        json={"p0_deck": "fire", "p1_deck": "water_grass", "seed": 42},
    )
    assert created.status_code == 201, created.text
    snapshot = created.json()
    validate("ui-snapshot", snapshot)

    assert snapshot["action_space"] >= 1
    assert snapshot["actions"], "setup must expose semantic actions"
    first = snapshot["actions"][0]
    assert first["kind"] != "engine_index"
    assert first["label"]
    assert first["index"] == snapshot["legal_actions"][0]["index"]


def test_card_catalog_and_decklist_parse(client):
    cards = client.get("/api/v1/cards")
    assert cards.status_code == 200
    catalog = cards.json()["cards"]
    assert len(catalog) > 1000
    assert any(card["name"] == "Emberling" for card in catalog)
    assert any(card.get("image") for card in catalog), "public card art URLs should be attached"
    with_art = next(card for card in catalog if card.get("image"))
    assert with_art["image"] == f"/api/v1/card-images/{with_art['id']}", "UI must use the proxy"
    assert with_art["image_source"].startswith("https://assets.tcgdex.net/")
    assert not any(card["name"] == "Emberling" and card.get("image") for card in catalog)

    example = client.get("/api/v1/decks/example")
    assert example.status_code == 200
    text = example.json()["text"]

    parsed = client.post("/api/v1/decks/parse", json={"text": text})
    assert parsed.status_code == 200, parsed.text
    assert parsed.json()["count"] == 60

    bad = client.post("/api/v1/decks/parse", json={"text": "Pokémon: 1\n1 Emberling OBF 26"})
    assert bad.status_code == 400
    assert bad.json()["error"]["code"] == "invalid_deck"


def test_explicit_card_id_decks(client):
    text = client.get("/api/v1/decks/example").json()["text"]
    ids = client.post("/api/v1/decks/parse", json={"text": text}).json()["card_ids"]
    assert len(ids) == 60 and all(isinstance(i, int) for i in ids)

    created = client.post(
        "/api/v1/matches",
        json={"p0_deck": ids, "p1_deck": ids, "seed": 7},
    )
    assert created.status_code == 201, created.text
    assert created.json()["match_id"]


def test_snapshot_log_after_action(client):
    created = client.post(
        "/api/v1/matches",
        json={"p0_deck": "fire", "p1_deck": "water_grass", "seed": 42},
    )
    assert created.status_code == 201
    snapshot = created.json()
    match_id = snapshot["match_id"]
    action = snapshot["actions"][0]["index"]

    advanced = client.post(
        f"/api/v1/matches/{match_id}/actions", json={"seat": 0, "action": action}
    ).json()
    assert advanced["log"], "snapshot should include battle log entries"
    assert advanced["log"][0]["type"] == "action"

    log = client.get(f"/api/v1/matches/{match_id}/log?seat=0").json()
    assert log["entries"][0]["type"] == "action"
