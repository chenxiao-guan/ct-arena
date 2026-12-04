"""Deck resolution: built-in ct-engine decks or an explicit 60-card list."""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Sequence
from functools import lru_cache
from typing import Any

from .errors import EngineUnavailable, InvalidDeck

ENGINE_DECK_SIZE = 60

_CARD_KIND_TRAINER = 1
_CARD_KIND_ENERGY = 2
_BASIC_ENERGY_FLAG = 8
_ACE_SPEC_FLAG = 128

_PLACEHOLDER_LINE_SUFFIX = "Basic {R} Energy SVE 2"
_PLACEHOLDER_CARD_NAME = "Basic Fire Energy"

_UNKNOWN_CARD_LINE_RE = re.compile(r"^line\s+(\d+):\s+unknown (?:card|energy)\b")
_CARD_LINE_RE = re.compile(r"^\s*(\d+)\s+(.+?)\s*$")
_TRAILING_VARIANT_RE = re.compile(r"\s+(?:PH|RH)$", re.IGNORECASE)
_SET_AND_NUM_RE = re.compile(r"\s+[A-Za-z0-9][A-Za-z0-9-]*\s+[A-Za-z0-9/]*\d[A-Za-z0-9/]*$")
_NUM_ONLY_RE = re.compile(r"\s+[A-Za-z0-9/]*\d[A-Za-z0-9/]*$")
# PTCG rules treat all character-subtitled printings of Boss's Orders and
# Professor's Research as the same card (sharing the 4-copy limit).
_SUBTITLE_CANONICAL_RE = re.compile(
    r"^(boss's orders|professor's research)\s*\([^()]+\)$",
    re.IGNORECASE,
)
_ENERGY_SYMBOLS = {
    "g": "Grass",
    "r": "Fire",
    "w": "Water",
    "l": "Lightning",
    "p": "Psychic",
    "f": "Fighting",
    "d": "Darkness",
    "m": "Metal",
}
_ENERGY_SYMBOL_RE = re.compile(r"\{([grwlpfdm])\}", re.IGNORECASE)
_BASIC_ENERGY_SHORT_RE = re.compile(
    r"^(grass|fire|water|lightning|psychic|fighting|darkness|metal)\s+energy$",
    re.IGNORECASE,
)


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


@lru_cache(maxsize=1)
def _fallback_catalog() -> tuple[dict[int, dict[str, Any]], dict[str, dict[str, Any]], int]:
    """Build cached lookup tables for Trainer/Energy reprint fallback."""
    try:
        import ct_engine
    except ImportError as exc:  # pragma: no cover
        raise EngineUnavailable("ct_engine is required to parse PTCGL decklists") from exc

    cards = list(ct_engine.all_card_data())
    by_id: dict[int, dict[str, Any]] = {}
    counts: Counter[str] = Counter()
    candidates: dict[str, dict[str, Any]] = {}
    placeholder_id: int | None = None

    for card in cards:
        cid = int(card["id"])
        by_id[cid] = card
        name = str(card.get("name", ""))
        if name == _PLACEHOLDER_CARD_NAME:
            placeholder_id = cid
        if card.get("kind") in (_CARD_KIND_TRAINER, _CARD_KIND_ENERGY):
            key = name.lower()
            counts[key] += 1
            candidates[key] = card

    # Only allow unambiguous Trainer/Energy names (defensive guard against future dupes).
    trainer_energy_by_name = {key: card for key, card in candidates.items() if counts[key] == 1}
    if placeholder_id is None:  # pragma: no cover
        raise EngineUnavailable(f"placeholder card {_PLACEHOLDER_CARD_NAME!r} missing from ct_engine")
    return by_id, trainer_energy_by_name, placeholder_id


def _normalize_candidate_name(raw: str) -> str:
    """Normalize a Trainer/Energy card name for reprint matching."""
    name = (
        raw.replace("\u2019", "'")
        .replace("\u2018", "'")
        .replace("\uff08", "(")
        .replace("\uff09", ")")
    )
    name = re.sub(r"\s+", " ", name).strip()

    subtitle_match = _SUBTITLE_CANONICAL_RE.match(name)
    if subtitle_match:
        name = subtitle_match.group(1)

    name = _ENERGY_SYMBOL_RE.sub(lambda m: _ENERGY_SYMBOLS[m.group(1).lower()], name)
    name = re.sub(r"\s+", " ", name).strip()

    short_energy = _BASIC_ENERGY_SHORT_RE.match(name)
    if short_energy:
        return f"basic {short_energy.group(1).lower()} energy"

    return name.lower()


def _resolve_trainer_or_energy_fallback(
    line: str,
    trainer_energy_by_name: dict[str, dict[str, Any]],
) -> tuple[int, dict[str, Any], str] | None:
    """Resolve an unknown PTCGL line if it unambiguously names a Trainer or Energy."""
    match = _CARD_LINE_RE.match(line)
    if not match:
        return None
    count = int(match.group(1))
    if count <= 0:
        return None

    original_spec = match.group(2).strip()
    cleaned = _TRAILING_VARIANT_RE.sub("", original_spec).strip()

    candidates: list[str] = []
    for cand in (
        cleaned,
        _SET_AND_NUM_RE.sub("", cleaned).strip(),
        _NUM_ONLY_RE.sub("", cleaned).strip(),
    ):
        if cand and cand not in candidates:
            candidates.append(cand)

    for cand in candidates:
        key = _normalize_candidate_name(cand)
        card = trainer_energy_by_name.get(key)
        if card is not None:
            return count, card, original_spec
    return None


def _validate_resolved_deck(card_ids: list[int], by_id: dict[int, dict[str, Any]]) -> None:
    """Enforce deck size, 4-copy limit, and 1-ACE-SPEC limit after fallback substitution."""
    if len(card_ids) != ENGINE_DECK_SIZE:
        raise InvalidDeck(
            f"decklist must contain exactly {ENGINE_DECK_SIZE} cards, found {len(card_ids)}"
        )

    copies_by_name: Counter[str] = Counter()
    ace_spec_count = 0
    for cid in card_ids:
        card = by_id.get(cid)
        if card is None:  # pragma: no cover
            continue
        flags = int(card.get("flags", 0))
        name = str(card.get("name", cid))
        if not (flags & _BASIC_ENERGY_FLAG):
            copies_by_name[name] += 1
            if copies_by_name[name] > 4:
                raise InvalidDeck(f"more than 4 copies of '{name}' in decklist")
        if flags & _ACE_SPEC_FLAG:
            ace_spec_count += 1
            if ace_spec_count > 1:
                raise InvalidDeck(
                    f"decklist may contain at most 1 ACE SPEC card (second found: '{name}')"
                )


def parse_decklist_with_remaps(text: str) -> tuple[list[int], list[dict[str, Any]]]:
    """Parse a PTCGL decklist into 60 engine card ids, with Trainer/Energy reprint fallback.

    Pokémon printings are never remapped by name because different printings of the
    same Pokémon can have different HP, attacks, or abilities.
    """
    try:
        import ct_engine
    except ImportError as exc:  # pragma: no cover
        raise EngineUnavailable("ct_engine is required to parse PTCGL decklists") from exc

    try:
        card_ids = ct_engine.parse_ptcgl_decklist(text)
    except ValueError as initial_exc:
        exc: ValueError = initial_exc
    else:
        return [int(card_id) for card_id in card_ids], []

    by_id, trainer_energy_by_name, placeholder_id = _fallback_catalog()
    working_lines = text.splitlines()
    substitutions: dict[int, tuple[int, dict[str, Any], str]] = {}

    while True:
        unknown_match = _UNKNOWN_CARD_LINE_RE.match(str(exc))
        if not unknown_match:
            raise InvalidDeck(str(exc)) from exc

        idx = int(unknown_match.group(1)) - 1
        if idx < 0 or idx >= len(working_lines) or idx in substitutions:
            raise InvalidDeck(str(exc)) from exc

        resolved = _resolve_trainer_or_energy_fallback(working_lines[idx], trainer_energy_by_name)
        if resolved is None:
            raise InvalidDeck(str(exc)) from exc

        count, card, original_spec = resolved
        substitutions[idx] = (count, card, original_spec)
        working_lines[idx] = f"{count} {_PLACEHOLDER_LINE_SUFFIX}"

        try:
            raw_ids = ct_engine.parse_ptcgl_decklist("\n".join(working_lines))
        except ValueError as next_exc:
            exc = next_exc
            continue
        break

    card_ids = [int(card_id) for card_id in raw_ids]

    # Replace placeholder entries in their original line-order positions.
    offset = 0
    for idx, line in enumerate(working_lines):
        line_match = _CARD_LINE_RE.match(line)
        if not line_match:
            continue
        line_count = int(line_match.group(1))
        if idx in substitutions:
            sub_count, card, _ = substitutions[idx]
            target_id = int(card["id"])
            span = card_ids[offset : offset + sub_count]
            if len(span) == sub_count and all(cid == placeholder_id for cid in span):
                card_ids[offset : offset + sub_count] = [target_id] * sub_count
            else:  # pragma: no cover
                replaced = 0
                for pos, cid in enumerate(card_ids):
                    if cid == placeholder_id:
                        card_ids[pos] = target_id
                        replaced += 1
                        if replaced == sub_count:
                            break
        offset += line_count

    _validate_resolved_deck(card_ids, by_id)

    remapped = [
        {
            "line": idx + 1,
            "original": original_spec,
            "resolved_name": str(card["name"]),
            "card_id": int(card["id"]),
            "count": count,
        }
        for idx, (count, card, original_spec) in sorted(substitutions.items())
    ]
    return card_ids, remapped


def parse_decklist(text: str) -> list[int]:
    """Parse a PTCGL decklist into 60 engine card ids."""
    card_ids, _ = parse_decklist_with_remaps(text)
    return card_ids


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
