"""Agent registry used to wire seats to policies."""

from __future__ import annotations

from collections.abc import Callable

from ..errors import UnknownAgent
from .base import Agent
from .builtin import HeuristicAgent, RandomAgent

AgentFactory = Callable[[], Agent]


class AgentRegistry:
    def __init__(self) -> None:
        self._factories: dict[str, AgentFactory] = {}

    def register(self, agent_id: str, factory: AgentFactory) -> None:
        if not agent_id:
            raise ValueError("agent id must be non-empty")
        if agent_id in self._factories:
            raise ValueError(f"agent {agent_id!r} is already registered")
        self._factories[agent_id] = factory

    def create(self, agent_id: str) -> Agent:
        try:
            factory = self._factories[agent_id]
        except KeyError as exc:
            known = ", ".join(self.ids())
            raise UnknownAgent(f"unknown agent {agent_id!r}; known: {known}") from exc
        return factory()

    def ids(self) -> list[str]:
        return sorted(self._factories)


def default_registry() -> AgentRegistry:
    registry = AgentRegistry()
    registry.register("random", RandomAgent)
    registry.register("heuristic", HeuristicAgent)
    return registry
