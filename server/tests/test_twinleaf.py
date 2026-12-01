"""Twinleaf adapter: public-state mapping and hand secrecy."""

from __future__ import annotations

import json

from ct_arena.twinleaf import adapter
from ct_arena.twinleaf.prompts import PENDING_KIND_TO_PROMPT, prompt_name

from tests.contract_utils import FIXTURE_DIR, validate


def _midgame():
    return json.loads((FIXTURE_DIR / "snapshot.midgame.seat1.json").read_text(encoding="utf-8"))


def test_adapter_maps_own_and_public_zones_only():
    snapshot = _midgame()
    state = adapter.to_twinleaf_state(snapshot)
    validate("twinleaf-state", state)

    seat = snapshot["seat"]
    own = state["players"][seat]
    opponent = state["players"][1 - seat]

    assert own["hand"] == snapshot["view"]["my_hand"]
    assert own["handCount"] == len(snapshot["view"]["my_hand"])
    assert opponent["hand"] is None
    assert opponent["handCount"] == snapshot["view"]["opp_hand_count"]
    assert "opp_hand" not in json.dumps(state)


def test_adapter_attaches_visibility_filtered_events():
    snapshot = _midgame()
    events = json.loads(
        (FIXTURE_DIR / "event-log.midgame.seat1.json").read_text(encoding="utf-8")
    )["events"]
    state = adapter.to_twinleaf_state(snapshot, events)
    assert state["logs"] == events


def test_adapter_maps_prompt_type():
    initial = json.loads(
        (FIXTURE_DIR / "snapshot.initial.seat0.json").read_text(encoding="utf-8")
    )
    state = adapter.to_twinleaf_state(initial)
    assert state["prompt"]["pendingKind"] == 1
    assert state["prompt"]["type"] == "ChooseActive"
    assert state["prompt"]["actions"] == initial["legal_actions"]


def test_prompt_name_handles_none_and_unknown():
    assert prompt_name(0) is None
    assert prompt_name(1) == "ChooseActive"
    assert prompt_name(28) == "FinishEndTurn"
    assert prompt_name(999) is None
    assert len(PENDING_KIND_TO_PROMPT) == 29
