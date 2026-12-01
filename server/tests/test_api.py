"""REST API behaviour, fog isolation, agents, and schema conformance."""

from __future__ import annotations

import pytest

from tests.conftest import CARDS
from tests.contract_utils import validate


def _create(client, **overrides):
    body = {"p0_deck": CARDS, "p1_deck": CARDS, "seed": 1}
    body.update(overrides)
    response = client.post("/api/v1/matches", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def test_health_and_version(client):
    health = client.get("/healthz")
    assert health.status_code == 200
    assert health.json()["status"] == "ok"
    assert health.json()["engine_injected"] is True

    ready = client.get("/readyz")
    assert ready.status_code == 200
    assert ready.json()["ready"] is True

    version = client.get("/api/v1/version")
    assert version.status_code == 200
    assert version.json()["protocol"] == "ct-ui/1"


def test_deck_and_agent_listing(client):
    agents = client.get("/api/v1/agents")
    assert agents.status_code == 200
    assert agents.json()["agents"] == ["heuristic", "random"]


def test_create_match_returns_fog_isolated_snapshot(client):
    snapshot = _create(client)
    validate("ui-snapshot", snapshot)

    assert snapshot["protocol"] == "ct-ui/1"
    assert snapshot["seat"] == 0
    assert snapshot["seq"] == 0
    assert snapshot["mode"] == "human_vs_human"
    assert snapshot["view"]["viewer"] == 0
    assert "opp_hand" not in snapshot["view"]
    assert snapshot["legal_actions"]
    assert all(action["kind"] == "engine_index" for action in snapshot["legal_actions"])
    assert [seat["kind"] for seat in snapshot["seats"]] == ["human", "human"]


def test_legal_actions_are_private_to_acting_seat(client, match_id):
    seat0 = client.get(f"/api/v1/matches/{match_id}/legal?seat=0").json()
    seat1 = client.get(f"/api/v1/matches/{match_id}/legal?seat=1").json()
    assert seat0["legal_actions"]
    assert seat1["legal_actions"] == []


def test_submit_action_advances_seq_and_turn(client, match_id):
    first = client.post(
        f"/api/v1/matches/{match_id}/actions", json={"seat": 0, "action": 0}
    )
    assert first.status_code == 200, first.text
    snapshot = first.json()
    assert snapshot["seq"] == 1
    assert snapshot["view"]["acting_player"] == 1

    seat1_legal = client.get(f"/api/v1/matches/{match_id}/legal?seat=1").json()
    assert seat1_legal["legal_actions"]


def test_reject_action_from_wrong_seat(client, match_id):
    response = client.post(
        f"/api/v1/matches/{match_id}/actions", json={"seat": 1, "action": 0}
    )
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "not_your_turn"


def test_reject_illegal_action(client, match_id):
    response = client.post(
        f"/api/v1/matches/{match_id}/actions", json={"seat": 0, "action": 99}
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "illegal_action"


def test_reject_invalid_seat_query(client, match_id):
    assert client.get(f"/api/v1/matches/{match_id}/view?seat=2").status_code == 422


def test_unknown_match_is_404(client):
    response = client.get("/api/v1/matches/nope/view?seat=0")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "match_not_found"


def test_action_log_and_log_endpoint(client, match_id):
    response = client.post(
        f"/api/v1/matches/{match_id}/actions", json={"seat": 0, "action": 0}
    )
    assert response.status_code == 200, response.text
    snapshot = response.json()
    assert snapshot["log"], "snapshot must carry the battle log"
    assert snapshot["log"][0]["type"] == "action"
    assert snapshot["log"][0]["seat"] == 0

    log = client.get(f"/api/v1/matches/{match_id}/log?seat=0").json()
    assert log["seat"] == 0
    assert any(entry["type"] == "action" for entry in log["entries"])


def test_events_endpoint_is_scoped_and_schema_valid(client, match_id):
    client.post(f"/api/v1/matches/{match_id}/actions", json={"seat": 0, "action": 0})
    payload = client.get(f"/api/v1/matches/{match_id}/events?seat=0").json()
    validate("event-log", payload)
    assert payload["seat"] == 0
    assert len(payload["events"]) == 1


def test_oracle_is_disabled_by_default(client, match_id):
    response = client.get(f"/api/v1/matches/{match_id}/oracle?seat=0")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "oracle_disabled"


def test_oracle_can_be_enabled_explicitly(oracle_client):
    # The registry is per-app, so create the match in this app.
    snapshot = _create(oracle_client)
    response = oracle_client.get(
        f"/api/v1/matches/{snapshot['match_id']}/oracle?seat=0"
    )
    assert response.status_code == 200, response.text
    assert response.json()["view"]["opp_hand"] == [90, 91, 92]


def test_agent_seat_rejects_manual_actions_and_supports_ai_step(client):
    snapshot = _create(client, p1_agent="random")
    match_id = snapshot["match_id"]
    assert snapshot["mode"] == "human_vs_ai"

    manual = client.post(
        f"/api/v1/matches/{match_id}/actions", json={"seat": 1, "action": 0}
    )
    assert manual.status_code == 409
    assert manual.json()["error"]["code"] == "seat_not_human"

    client.post(f"/api/v1/matches/{match_id}/actions", json={"seat": 0, "action": 0})
    ai = client.post(f"/api/v1/matches/{match_id}/ai-step", json={"seat": 1})
    assert ai.status_code == 200, ai.text
    assert ai.json()["seq"] == 2


def test_ai_vs_ai_play_until_finished(client):
    snapshot = _create(client, p0_agent="random", p1_agent="random")
    match_id = snapshot["match_id"]
    assert snapshot["mode"] == "ai_vs_ai"

    for _ in range(10):
        summary = client.get(f"/api/v1/matches/{match_id}").json()
        if summary["is_over"]:
            break
        view = client.get(f"/api/v1/matches/{match_id}/view?seat=0").json()
        acting = view["view"]["acting_player"]
        assert acting in (0, 1)
        response = client.post(f"/api/v1/matches/{match_id}/ai-step", json={"seat": acting})
        assert response.status_code == 200, response.text

    summary = client.get(f"/api/v1/matches/{match_id}").json()
    assert summary["is_over"] is True
    assert summary["seq"] == 6
    assert summary["winner"] == 0

    finished = client.post(
        f"/api/v1/matches/{match_id}/ai-step", json={"seat": 0}
    )
    assert finished.status_code == 409
    assert finished.json()["error"]["code"] == "match_finished"


def test_invalid_deck_and_unknown_agent(client):
    bad_deck = client.post(
        "/api/v1/matches", json={"p0_deck": [1, 2], "p1_deck": CARDS}
    )
    assert bad_deck.status_code == 400
    assert bad_deck.json()["error"]["code"] == "invalid_deck"

    unknown_agent = client.post(
        "/api/v1/matches", json={"p0_deck": CARDS, "p1_deck": CARDS, "p0_agent": "nope"}
    )
    assert unknown_agent.status_code == 400
    assert unknown_agent.json()["error"]["code"] == "unknown_agent"


def test_delete_match(client, match_id):
    assert client.delete(f"/api/v1/matches/{match_id}").status_code == 200
    assert client.get(f"/api/v1/matches/{match_id}").status_code == 404


@pytest.mark.parametrize("field", ["p0_deck", "p1_deck"])
def test_create_requires_both_decks(client, field):
    body = {"p0_deck": CARDS, "p1_deck": CARDS}
    body.pop(field)
    assert client.post("/api/v1/matches", json=body).status_code == 422
