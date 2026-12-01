"""The narrow port between the arena and the native ct-engine.

Everything in the server talks to :class:`GameHandle`; only :func:`load_game_factory`
imports the PyO3 module. That keeps the API/rooms/agent layers testable without the
native wheel and keeps the engine swap surface small.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from typing import Any, Protocol, runtime_checkable

from .errors import EngineUnavailable

GameFactory = Callable[[Sequence[int], Sequence[int], int], "GameHandle"]


@runtime_checkable
class GameHandle(Protocol):
    """Minimal, serializer-stable surface of ``ct_engine.Game`` used by the arena."""

    def view(self, seat: int) -> dict[str, Any]: ...

    def oracle(self, seat: int) -> dict[str, Any]: ...

    def legal_actions(self) -> list[int]: ...

    def step(self, action: int) -> None: ...

    def is_over(self) -> bool: ...

    def events(self, seat: int | None) -> list[dict[str, Any]]: ...


class CtEngineGame:
    """Adapter over a single ``ct_engine.Game`` instance."""

    def __init__(self, game: Any) -> None:
        self._game = game

    def view(self, seat: int) -> dict[str, Any]:
        return self._game.observe_view(seat)

    def oracle(self, seat: int) -> dict[str, Any]:
        return self._game.omniscient_view(seat)

    def legal_actions(self) -> list[int]:
        return [int(action) for action in self._game.legal_actions()]

    def step(self, action: int) -> None:
        self._game.step(int(action))

    def is_over(self) -> bool:
        return bool(self._game.is_over())

    def events(self, seat: int | None) -> list[dict[str, Any]]:
        if seat is None:
            return list(self._game.event_log())
        return list(self._game.event_log(viewer=seat))

    def supports_ui_protocol(self) -> bool:
        """True when the wheel exposes the engine-side ct-ui/1 API."""
        return hasattr(self._game, "ui_snapshot") and hasattr(self._game, "action_descriptors")

    def ui_snapshot(self, seat: int) -> dict[str, Any]:
        return dict(self._game.ui_snapshot(seat))

    def action_descriptors(self, seat: int) -> list[dict[str, Any]]:
        return [dict(action) for action in self._game.action_descriptors(seat)]


def load_game_factory() -> GameFactory:
    """Import ``ct_engine`` lazily and return a game factory.

    Raises :class:`EngineUnavailable` with actionable install guidance when the
    native module is missing (wheel not on PyPI yet).
    """
    try:
        import ct_engine
    except ImportError as exc:  # pragma: no cover - exercised only without the wheel
        raise EngineUnavailable(
            "ct_engine is not importable. Install a local ct-engine wheel (see README "
            "'Install the engine') or run `maturin develop --release` in ct-engine/py."
        ) from exc

    def factory(deck_p0: Sequence[int], deck_p1: Sequence[int], seed: int) -> CtEngineGame:
        return CtEngineGame(ct_engine.Game(deck_p0, deck_p1, seed=seed))

    return factory


def card_catalog() -> list[dict[str, Any]]:
    """Card metadata for the web UI (names, HP, attacks, ...)."""
    try:
        import ct_engine
    except ImportError as exc:  # pragma: no cover
        raise EngineUnavailable("ct_engine is required to read the card catalog") from exc
    return [dict(card) for card in ct_engine.all_card_data()]


def engine_info() -> dict[str, Any]:
    """Best-effort engine version/availability probe used by health endpoints."""
    try:
        import ct_engine  # noqa: F401
    except ImportError:
        return {"available": False, "version": None}
    version = None
    try:
        from importlib.metadata import version as dist_version

        version = dist_version("ct-engine")
    except Exception:  # noqa: BLE001 - metadata is best effort
        version = getattr(ct_engine, "__version__", None)
    return {"available": True, "version": version}
