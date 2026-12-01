"""Deterministic in-memory game double matching the GameHandle port.

Lets the API/rooms/agent/protocol layers be tested without the native wheel.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any


class FakeGame:
    def __init__(
        self,
        deck_p0: Sequence[int],
        deck_p1: Sequence[int],
        seed: int,
        *,
        max_steps: int = 6,
    ) -> None:
        self.deck_p0 = list(deck_p0)
        self.deck_p1 = list(deck_p1)
        self.seed = seed
        self.max_steps = max_steps
        self._steps = 0
        self._acting = 0
        self._turn = 1
        self._over = False

    def view(self, seat: int) -> dict[str, Any]:
        return {
            "viewer": seat,
            "turn": self._turn,
            "phase": "Finished" if self._over else "PlayerTurn",
            "active_player": 0,
            "first_player": 0,
            "acting_player": None if self._over else self._acting,
            "winner": 0 if self._over else None,
            "pending_kind": 0,
            "pending_is_mine": False,
            "my_hand": [10, 11, 12] if seat == 0 else [20, 21],
            "my_deck_count": 40,
            "my_discard": [],
            "my_lost_zone": [],
            "my_prizes_left": 6,
            "my_face_up_prizes": [None, None, None, None, None, None],
            "my_active": {"occupied": False},
            "my_bench": [],
            "my_bench_limit": 5,
            "my_known_prize_pool": [],
            "my_known_deck_top": [],
            "opp_hand_count": 3,
            "opp_deck_count": 40,
            "opp_discard": [],
            "opp_lost_zone": [],
            "opp_prizes_left": 6,
            "opp_face_up_prizes": [None, None, None, None, None, None],
            "opp_active": {"occupied": False},
            "opp_bench": [],
            "opp_bench_limit": 5,
            "events": [],
            "legal_actions": [] if self._over or self._acting != seat else self.legal_actions(),
        }

    def oracle(self, seat: int) -> dict[str, Any]:
        payload = self.view(seat)
        payload["opp_hand"] = [90, 91, 92]
        return payload

    def legal_actions(self) -> list[int]:
        return [] if self._over else [0, 1, 2]

    def step(self, action: int) -> None:
        if self._over:
            raise RuntimeError("game is over")
        if action not in self.legal_actions():
            raise ValueError(f"illegal action {action}")
        self._steps += 1
        self._acting ^= 1
        if self._steps % 2 == 0:
            self._turn += 1
        if self._steps >= self.max_steps:
            self._over = True

    def is_over(self) -> bool:
        return self._over

    def events(self, seat: int | None) -> list[dict[str, Any]]:
        return [
            {
                "seq": i,
                "turn": 0,
                "actor": i % 2,
                "kind": "ActionTaken",
                "card_def": 0,
                "value": 0,
                "slot": 255,
                "visibility": "Public",
            }
            for i in range(self._steps)
        ]
