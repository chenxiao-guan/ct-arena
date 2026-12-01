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


def resolve_deck(spec: str | Sequence[int]) -> list[int]:
    """Resolve a deck name or explicit card-id list into a 60-card list."""
    if isinstance(spec, str):
        decks = _builtin_decks()
        try:
            return list(decks[spec])
        except KeyError as exc:
            available = ", ".join(sorted(decks))
            raise InvalidDeck(f"unknown built-in deck {spec!r}; available: {available}") from exc

    deck = list(spec)
    if not all(isinstance(card, int) and not isinstance(card, bool) and card >= 0 for card in deck):
        raise InvalidDeck("explicit decks must be a list of non-negative integer card ids")
    if len(deck) != ENGINE_DECK_SIZE:
        raise InvalidDeck(
            f"explicit decks must contain exactly {ENGINE_DECK_SIZE} cards, got {len(deck)}"
        )
    return deck


def deck_label(spec: str | Sequence[int]) -> str:
    """Human-readable label persisted on the match summary."""
    return spec if isinstance(spec, str) else "custom"


def parse_decklist(text: str) -> list[int]:
    """Parse a PTCGL decklist into 60 engine card ids."""
    try:
        import ct_engine
    except ImportError as exc:  # pragma: no cover
        raise EngineUnavailable("ct_engine is required to parse PTCGL decklists") from exc
    try:
        card_ids = ct_engine.parse_ptcgl_decklist(text)
    except ValueError as exc:
        raise InvalidDeck(str(exc)) from exc
    return [int(card_id) for card_id in card_ids]


#: Example PTCGL list (Charizard ex / Pidgeot ex), used by the demo page.
EXAMPLE_DECKLIST = """Pokémon: 19
3 Charmander OBF 26
1 Charmander MEW 4
2 Charmeleon PAF 8
3 Charizard ex OBF 125
2 Pidgey OBF 162
1 Pidgeotto MEW 17
2 Pidgeot ex OBF 164
2 Duskull SFA 18
1 Dusclops SFA 19
1 Dusknoir SFA 20
1 Fezandipiti ex SFA 38

Trainer: 34
4 Buddy-Buddy Poffin TEF 144
4 Ultra Ball SVI 196
4 Rare Candy SVI 191
2 Nest Ball SVI 181
2 Super Rod PAL 188
2 Night Stretcher SFA 61
2 Counter Catcher PAR 160
1 Prime Catcher TEF 157
4 Arven SVI 166
4 Iono PAL 185
2 Boss's Orders PAL 172
1 Defiance Band SVI 169
1 Rescue Board TEF 159
1 Artazon PAL 171

Energy: 7
7 Basic {R} Energy SVE 2
"""
