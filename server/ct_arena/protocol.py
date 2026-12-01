"""Builder for the ``ct-ui/1`` wire envelope.

Two modes:

* **Engine UI mode** — when the wheel exposes ``Game.ui_snapshot`` /
  ``action_descriptors``, the engine snapshot is the source of truth for
  ``view``/``actions``/``pending`` and the arena only adds match identity,
  sequencing, seats, and result.
* **Legacy mode** — older wheels (``ct-engine==0.1.0`` without the UI API) fall
  back to ``observe_view`` plus raw ``engine_index`` action descriptors.

Both modes preserve the same fog-of-war boundary: one seat per payload, and
legal actions only for the acting seat.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from . import PROTOCOL, __version__
from .twinleaf.prompts import prompt_name

#: Legacy action kind used before the engine emits semantic descriptors.
UI_ACTION_KIND_PLACEHOLDER = "engine_index"

#: Engine snapshot fields passed through unchanged when present.
_ENGINE_FIELDS = ("action_space", "pending", "next_event_seq", "oldest_event_seq")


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
    engine_snapshot: Mapping[str, Any] | None = None,
    log: Sequence[Mapping[str, Any]] | None = None,
) -> dict[str, Any]:
    winner = view.get("winner")
    envelope: dict[str, Any] = {
        "protocol": PROTOCOL,
        "server_version": __version__,
        "match_id": match_id,
        "seat": seat,
        "seq": seq,
        "mode": mode,
        "is_over": bool(is_over),
        "result": {"winner": winner} if is_over else None,
    }

    if engine_snapshot is not None:
        actions = [dict(action) for action in engine_snapshot.get("actions", [])]
        for field in _ENGINE_FIELDS:
            if field in engine_snapshot:
                envelope[field] = engine_snapshot[field]
        envelope["view"] = dict(engine_snapshot.get("view", view))
        envelope["actions"] = actions
        envelope["legal_actions"] = actions if actions else build_ui_actions(legal_indices)
    else:
        envelope["view"] = dict(view)
        envelope["legal_actions"] = build_ui_actions(legal_indices)

    envelope["prompt"] = build_prompt(
        int(envelope["view"].get("pending_kind", 0)),
        bool(envelope["view"].get("pending_is_mine", False)),
    )
    envelope["seats"] = build_seat_descriptors(seats)
    if log is not None:
        envelope["log"] = [dict(entry) for entry in log]
    return envelope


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
