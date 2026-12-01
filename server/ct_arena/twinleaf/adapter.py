"""ct-ui/1 snapshot -> Twinleaf public state.

The fork renders a ptcg-server-like ``State`` with both players' public zones and a
prompt layer. We keep the mapping deliberately small and total: unknown fields are
dropped rather than leaked, and the opponent's hand is represented only by a count.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from .prompts import prompt_name


def _slot(raw: Mapping[str, Any] | None) -> dict[str, Any] | None:
    if not raw or not raw.get("occupied"):
        return None
    return {
        "card": raw.get("top_card_def", 0),
        "stack": list(raw.get("pokemon_stack_defs", [])),
        "energy": list(raw.get("energy_defs", [])),
        "tools": list(raw.get("tool_defs", [])),
        "damage": int(raw.get("damage", 0)),
        "maxHp": int(raw.get("max_hp", 0)),
        "conditions": int(raw.get("conditions", 0)),
        "retreatCost": int(raw.get("retreat_cost", 0)),
    }


def _own_player(view: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "hand": list(view.get("my_hand", [])),
        "handCount": len(view.get("my_hand", [])),
        "deckCount": int(view.get("my_deck_count", 0)),
        "discard": list(view.get("my_discard", [])),
        "lostZone": list(view.get("my_lost_zone", [])),
        "prizesLeft": int(view.get("my_prizes_left", 0)),
        "prizes": list(view.get("my_face_up_prizes", [])),
        "active": _slot(view.get("my_active")),
        "bench": [_slot(slot) for slot in view.get("my_bench", []) if _slot(slot)],
        "benchLimit": int(view.get("my_bench_limit", 0)),
    }


def _opponent(view: Mapping[str, Any]) -> dict[str, Any]:
    # Never map opp hand contents: only the public count crosses this boundary.
    return {
        "hand": None,
        "handCount": int(view.get("opp_hand_count", 0)),
        "deckCount": int(view.get("opp_deck_count", 0)),
        "discard": list(view.get("opp_discard", [])),
        "lostZone": list(view.get("opp_lost_zone", [])),
        "prizesLeft": int(view.get("opp_prizes_left", 0)),
        "prizes": list(view.get("opp_face_up_prizes", [])),
        "active": _slot(view.get("opp_active")),
        "bench": [_slot(slot) for slot in view.get("opp_bench", []) if _slot(slot)],
        "benchLimit": int(view.get("opp_bench_limit", 0)),
    }


def to_twinleaf_state(
    snapshot: Mapping[str, Any],
    events: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    """Adapt a ct-ui/1 snapshot into the fork's ``state`` payload."""
    view = snapshot["view"]
    seat = int(snapshot["seat"])
    opponent_seat = 1 - seat
    prompt_type = prompt_name(int(view.get("pending_kind", 0)))

    players: list[dict[str, Any] | None] = [None, None]
    players[seat] = _own_player(view)
    players[opponent_seat] = _opponent(view)

    return {
        "protocol": snapshot.get("protocol", "ct-ui/1"),
        "gameId": snapshot["match_id"],
        "seq": int(snapshot.get("seq", 0)),
        "turn": int(view.get("turn", 0)),
        "phase": view.get("phase"),
        "activePlayer": view.get("active_player"),
        "actingPlayer": view.get("acting_player"),
        "isOver": bool(snapshot.get("is_over", False)),
        "winner": view.get("winner"),
        "stadium": view.get("stadium_def"),
        "players": players,
        "prompt": {
            "type": prompt_type,
            "pendingKind": int(view.get("pending_kind", 0)),
            "isMine": bool(view.get("pending_is_mine", False)),
            "actions": list(snapshot.get("legal_actions", [])),
        },
        "logs": [dict(event) for event in (events or [])],
    }
