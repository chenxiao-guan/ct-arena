"""Baseline agents shipped with the skeleton."""

from __future__ import annotations

import random
from collections.abc import Sequence
from typing import Any


class RandomAgent:
    """Uniform random legal action, deterministic when seeded."""

    id = "random"

    def __init__(self, seed: int | None = None) -> None:
        self._rng = random.Random(seed)

    def choose(self, view: dict[str, Any], legal: Sequence[int]) -> int:
        if not legal:
            raise ValueError("RandomAgent received no legal actions")
        return int(self._rng.choice(list(legal)))


class HeuristicAgent:
    """Placeholder heuristic: always take the first legal action.

    Kept intentionally trivial until ct-engine#6 exposes semantic ``UiAction``
    descriptors; it exists to prove the plug-in path, not to play well.
    """

    id = "heuristic"

    def choose(self, view: dict[str, Any], legal: Sequence[int]) -> int:
        if not legal:
            raise ValueError("HeuristicAgent received no legal actions")
        return int(legal[0])
