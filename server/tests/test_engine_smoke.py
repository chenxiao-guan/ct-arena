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
