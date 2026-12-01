"""Agent plug-in interface.

An agent is stateless from the server's point of view: it receives the same
fog-of-war snapshot a human would see plus the legal action indices, and returns one
of those indices. Heavier policies (PyTorch/ONNX) register the same way and may keep
internal state; the registry creates one instance per match.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class Agent(Protocol):
    id: str

    def choose(self, view: dict[str, Any], legal: Sequence[int]) -> int: ...
