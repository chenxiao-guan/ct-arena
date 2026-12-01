"""Domain errors mapped to HTTP responses by the API layer."""

from __future__ import annotations


class ArenaError(Exception):
    """Base class for expected, client-facing failures."""

    code = "arena_error"
    status_code = 400

    def __init__(self, message: str, *, code: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code


class EngineUnavailable(ArenaError):
    code = "engine_unavailable"
    status_code = 503


class MatchNotFound(ArenaError):
    code = "match_not_found"
    status_code = 404


class MatchLimitReached(ArenaError):
    code = "match_limit_reached"
    status_code = 429


class InvalidSeat(ArenaError):
    code = "invalid_seat"
    status_code = 400


class InvalidDeck(ArenaError):
    code = "invalid_deck"
    status_code = 400


class SeatNotHuman(ArenaError):
    code = "seat_not_human"
    status_code = 409


class SeatNotAgent(ArenaError):
    code = "seat_not_agent"
    status_code = 409


class IllegalAction(ArenaError):
    code = "illegal_action"
    status_code = 422


class UnknownAction(ArenaError):
    code = "unknown_action"
    status_code = 400


class OracleDisabled(ArenaError):
    code = "oracle_disabled"
    status_code = 403


class UnknownAgent(ArenaError):
    code = "unknown_agent"
    status_code = 400


class NotYourTurn(ArenaError):
    code = "not_your_turn"
    status_code = 409


class MatchFinished(ArenaError):
    code = "match_finished"
    status_code = 409
