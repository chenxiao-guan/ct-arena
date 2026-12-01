"""Builder for the ``ct-ui/1`` wire envelope.

The protocol is a thin, fog-of-war-preserving envelope around ``Game.observe_view``:
the engine remains the single source of truth for the board, while the arena adds
match identity, sequencing, legal-action descriptors and prompt metadata.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from . import PROTOCOL, __version__
from .twinleaf.prompts import prompt_name

#: Until ct-engine#6 lands semantic UiAction descriptors, the arena exposes the raw
#: discrete action index and an explicit placeholder kind. The UI must still work.
UI_ACTION_KIND_PLACEHOLDER = "engine_index"


def build_ui_actions(indices: Iterable[int]) -> list[dict[str, Any]]:
    return [
        {"index": int(index), "kind": UI_ACTION_KIND_PLACEHOLDER, "label": f"Action {index}"}
        for index in indices
    ]


def build_prompt(pending_kind: int, pending_is_mine: bool) -> dict[str, Any]:
    return {
        "pending_kind": int(pending_kind),
        "pending_is_mine": bool(pending_is_mine),
        "prompt_type": prompt_name(int(pending_kind)),
    }


def build_seat_descriptors(
    seats: Mapping[int, Mapping[str, Any]],
) -> list[dict[str, Any]]:
    return [dict(seats[seat]) for seat in sorted(seats)]


def build_snapshot(
    *,
    match_id: str,
    seat: int,
    seq: int,
    mode: str,
    view: Mapping[str, Any],
    legal_indices: Sequence[int],
    is_over: bool,
    seats: Mapping[int, Mapping[str, Any]],
) -> dict[str, Any]:
    winner = view.get("winner")
    return {
        "protocol": PROTOCOL,
        "server_version": __version__,
        "match_id": match_id,
        "seat": seat,
        "seq": seq,
        "mode": mode,
        "is_over": bool(is_over),
        "result": {"winner": winner} if is_over else None,
        "view": dict(view),
        "legal_actions": build_ui_actions(legal_indices),
        "prompt": build_prompt(
            int(view.get("pending_kind", 0)), bool(view.get("pending_is_mine", False))
        ),
        "seats": build_seat_descriptors(seats),
    }


def build_event_log(
    *,
    match_id: str,
    seat: int,
    events: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    return {
        "protocol": PROTOCOL,
        "server_version": __version__,
        "match_id": match_id,
        "seat": seat,
        "events": [dict(event) for event in events],
    }
