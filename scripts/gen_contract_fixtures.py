#!/usr/bin/env python3
"""Regenerate deterministic ct-ui/1 golden fixtures from the native engine.

Requires `ct_engine` importable (local wheel or maturin develop). Run from repo root:

    python scripts/gen_contract_fixtures.py

The action sequence is fixed (`random.Random(7)` + engine seed 42), so output is
byte-stable across machines for the same engine build.
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "server"))

from ct_arena.engine import GameHandle, load_game_factory  # noqa: E402
from ct_arena.protocol import build_event_log, build_snapshot  # noqa: E402
from ct_arena.twinleaf.adapter import to_twinleaf_state  # noqa: E402

FIXTURES = ROOT / "contracts" / "ct-ui" / "1" / "fixtures"
ENGINE_SEED = 42
AGENT_SEED = 7
MIDGAME_STEPS = 18


def advance(game: GameHandle, steps: int) -> int:
    rng = random.Random(AGENT_SEED)
    taken = 0
    for _ in range(steps):
        if game.is_over():
            break
        legal = game.legal_actions()
        if not legal:
            break
        game.step(rng.choice(legal))
        taken += 1
    return taken


def snapshot(game: GameHandle, *, match_id: str, seat: int, seq: int) -> dict[str, Any]:
    view = game.view(seat)
    acting = view.get("acting_player")
    legal = game.legal_actions() if not game.is_over() and acting == seat else []
    supports = getattr(game, "supports_ui_protocol", None)
    engine_snapshot = game.ui_snapshot(seat) if callable(supports) and supports() else None
    return build_snapshot(
        match_id=match_id,
        seat=seat,
        seq=seq,
        mode="human_vs_human",
        view=view,
        legal_indices=legal,
        is_over=game.is_over(),
        seats={
            0: {"seat": 0, "kind": "human", "agent": None},
            1: {"seat": 1, "kind": "human", "agent": None},
        },
        engine_snapshot=engine_snapshot,
    )


def dump(name: str, payload: dict[str, Any]) -> None:
    FIXTURES.mkdir(parents=True, exist_ok=True)
    (FIXTURES / name).write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {name}")


def main() -> int:
    factory = load_game_factory()
    import ct_engine

    decks = ct_engine.builtin_decks()

    initial = factory(decks["fire"], decks["water_grass"], ENGINE_SEED)
    initial_snapshot = snapshot(initial, match_id="fixture-initial", seat=0, seq=0)
    dump("snapshot.initial.seat0.json", initial_snapshot)

    midgame = factory(decks["fire"], decks["water_grass"], ENGINE_SEED)
    seq = advance(midgame, MIDGAME_STEPS)
    mid = snapshot(midgame, match_id="fixture-midgame", seat=1, seq=seq)
    dump("snapshot.midgame.seat1.json", mid)

    events = build_event_log(
        match_id="fixture-midgame", seat=1, events=midgame.events(1)
    )
    dump("event-log.midgame.seat1.json", events)

    # Action descriptor fixture: first semantic (or legacy) action at the initial state.
    initial_actions = initial_snapshot.get("actions") or initial_snapshot.get("legal_actions") or []
    if initial_actions:
        dump("ui-action.initial.json", initial_actions[0])

    dump(
        "twinleaf-state.midgame.seat1.json",
        to_twinleaf_state(mid, midgame.events(1)),
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
