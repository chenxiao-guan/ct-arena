"""Agents package: plug-in protocol, built-in baselines, and the registry."""

from .base import Agent
from .builtin import HeuristicAgent, RandomAgent
from .registry import AgentRegistry, default_registry

__all__ = [
    "Agent",
    "AgentRegistry",
    "HeuristicAgent",
    "RandomAgent",
    "default_registry",
]
