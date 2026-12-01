"""Deck resolution: built-in ct-engine decks or an explicit 60-card list."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from .errors import EngineUnavailable, InvalidDeck

ENGINE_DECK_SIZE = 60


def _builtin_decks() -> dict[str, list[str]]:
    try:
        import ct_engine
    except ImportError as exc:  # pragma: no cover
        raise EngineUnavailable("ct_engine is required to resolve built-in decks") from exc
    return {name: list(deck) for name, deck in ct_engine.builtin_decks().items()}


def builtin_deck_index() -> dict[str, dict[str, Any]]:
    """Return ``{name: {"size": 60, "archetype": name}}`` for the API."""
    return {name: {"size": len(deck), "archetype": name} for name, deck in sorted(_builtin_decks().items())}


def resolve_deck(spec: str | Sequence[str]) -> list[str]:
    """Resolve a deck name or explicit card-id list into a 60-card list."""
    if isinstance(spec, str):
        decks = _builtin_decks()
        try:
            return list(decks[spec])
        except KeyError as exc:
            available = ", ".join(sorted(decks))
            raise InvalidDeck(f"unknown built-in deck {spec!r}; available: {available}") from exc

    deck = list(spec)
    if not all(isinstance(card, str) and card for card in deck):
        raise InvalidDeck("explicit decks must be a list of non-empty card-id strings")
    if len(deck) != ENGINE_DECK_SIZE:
        raise InvalidDeck(
            f"explicit decks must contain exactly {ENGINE_DECK_SIZE} cards, got {len(deck)}"
        )
    return deck


def deck_label(spec: str | Sequence[str]) -> str:
    """Human-readable label persisted on the match summary."""
    return spec if isinstance(spec, str) else "custom"
