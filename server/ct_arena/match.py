"""In-memory match state: deck binding, fog-isolated snapshots, action submission."""

from __future__ import annotations

import secrets
import threading
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any, Literal

from .agents.base import Agent
from .battle_log import build_entries, find_descriptor
from .engine import GameHandle
from .errors import (
    IllegalAction,
    InvalidSeat,
    MatchFinished,
    MatchLimitReached,
    MatchNotFound,
    NotYourTurn,
    SeatNotAgent,
    SeatNotHuman,
)
from .protocol import build_snapshot

SeatKind = Literal["human", "agent"]
Mode = Literal["human_vs_human", "human_vs_ai", "ai_vs_ai"]


@dataclass(frozen=True)
class Seat:
    index: int
    kind: SeatKind
    agent_id: str | None = None

    def as_payload(self) -> dict[str, Any]:
        return {"seat": self.index, "kind": self.kind, "agent": self.agent_id}


def new_match_id() -> str:
    return secrets.token_urlsafe(6)


def derive_mode(seats: Sequence[Seat]) -> Mode:
    agents = sum(1 for seat in seats if seat.kind == "agent")
    if agents == 0:
        return "human_vs_human"
    if agents == 1:
        return "human_vs_ai"
    return "ai_vs_ai"


@dataclass
class Match:
    id: str
    game: GameHandle
    seed: int
    seats: tuple[Seat, Seat]
    agents: Mapping[int, Agent]
    p0_deck: str
    p1_deck: str
    created_at: float = field(default_factory=time.time)
    seq: int = 0
    history: list[int] = field(default_factory=list)
    log: list[dict[str, Any]] = field(default_factory=list)
    _lock: threading.RLock = field(default_factory=threading.RLock, repr=False)

    @property
    def mode(self) -> Mode:
        return derive_mode(self.seats)

    def _seat(self, seat: int) -> Seat:
        if seat not in (0, 1):
            raise InvalidSeat("seat must be 0 or 1")
        return self.seats[seat]

    def _acting(self) -> int | None:
        acting = self.game.view(0).get("acting_player")
        return None if acting is None else int(acting)

    def _visible_legal(self, seat: int) -> list[int]:
        """Legal indices are only exposed to the seat that must act."""
        if self.game.is_over() or self._acting() != seat:
            return []
        return self.game.legal_actions()

    def _engine_snapshot(self, seat: int) -> dict[str, Any] | None:
        """Engine-side ct-ui/1 snapshot, when the installed wheel provides it."""
        supports = getattr(self.game, "supports_ui_protocol", None)
        if not callable(supports) or not supports():
            return None
        return self.game.ui_snapshot(seat)

    def _descriptor(self, seat: int, action: int) -> dict[str, Any]:
        snapshot = self._engine_snapshot(seat)
        return find_descriptor(snapshot.get("actions") if snapshot else None, action)

    def _record_action(
        self,
        seat: int,
        descriptor: Mapping[str, Any],
        before: Mapping[str, Any],
        after: Mapping[str, Any],
    ) -> None:
        self.log.extend(
            build_entries(
                actor=seat,
                seq=self.seq,
                descriptor=descriptor,
                before=before,
                after=after,
            )
        )
        if len(self.log) > 500:
            self.log = self.log[-500:]

    def visible_log(self, seat: int) -> list[dict[str, Any]]:
        with self._lock:
            self._seat(seat)
            entries: list[dict[str, Any]] = []
            for entry in self.log:
                visibility = entry.get("visibility", "public")
                if visibility == "public" or entry.get("seat") == seat:
                    entries.append(dict(entry))
                elif visibility == "player" and entry.get("type") == "action":
                    # Keep the other seat's log informative without revealing the card.
                    redacted = dict(entry)
                    redacted.update(
                        {
                            "label": "对手完成一次手牌选择",
                            "card": None,
                            "card_def": None,
                            "redacted": True,
                            "visibility": "public",
                        }
                    )
                    entries.append(redacted)
            return entries

    def snapshot(self, seat: int) -> dict[str, Any]:
        with self._lock:
            self._seat(seat)
            engine_snapshot = self._engine_snapshot(seat)
            view = engine_snapshot["view"] if engine_snapshot is not None else self.game.view(seat)
            return build_snapshot(
                match_id=self.id,
                seat=seat,
                seq=self.seq,
                mode=self.mode,
                view=view,
                legal_indices=self._visible_legal(seat),
                is_over=self.game.is_over(),
                seats={s.index: s.as_payload() for s in self.seats},
                engine_snapshot=engine_snapshot,
                log=self.visible_log(seat),
            )

    def view(self, seat: int) -> dict[str, Any]:
        with self._lock:
            self._seat(seat)
            return self.game.view(seat)

    def legal_actions(self, seat: int) -> list[dict[str, Any]]:
        with self._lock:
            self._seat(seat)
            snapshot = self.snapshot(seat)
            return snapshot["legal_actions"]

    def events(self, seat: int) -> list[dict[str, Any]]:
        with self._lock:
            self._seat(seat)
            return self.game.events(seat)

    def oracle(self, seat: int) -> dict[str, Any]:
        with self._lock:
            self._seat(seat)
            return self.game.oracle(seat)

    def submit(self, seat: int, action: int) -> dict[str, Any]:
        with self._lock:
            spec = self._seat(seat)
            if spec.kind != "human":
                raise SeatNotHuman(f"seat {seat} is controlled by agent {spec.agent_id!r}")
            if self.game.is_over():
                raise MatchFinished("match is already finished")
            acting = self._acting()
            if acting is not None and acting != seat:
                raise NotYourTurn(f"seat {acting} is acting, not seat {seat}")
            legal = self.game.legal_actions()
            if action not in legal:
                raise IllegalAction(f"action {action} is not legal at seq {self.seq}")
            before = self.game.view(seat)
            descriptor = self._descriptor(seat, action)
            self.game.step(action)
            self.history.append(int(action))
            self.seq += 1
            self._record_action(seat, descriptor, before, self.game.view(seat))
            return self.snapshot(seat)

    def ai_step(self, seat: int) -> dict[str, Any]:
        with self._lock:
            spec = self._seat(seat)
            if spec.kind != "agent":
                raise SeatNotAgent(f"seat {seat} is human-controlled")
            if self.game.is_over():
                raise MatchFinished("match is already finished")
            acting = self._acting()
            if acting is not None and acting != seat:
                raise NotYourTurn(f"seat {acting} is acting, not seat {seat}")
            agent = self.agents.get(seat)
            if agent is None:  # pragma: no cover - construction invariant
                raise SeatNotAgent(f"seat {seat} has no agent instance")
            legal = self.game.legal_actions()
            action = agent.choose(self.game.view(seat), legal)
            if action not in legal:
                raise IllegalAction(
                    f"agent {agent.id!r} chose illegal action {action} at seq {self.seq}"
                )
            before = self.game.view(seat)
            descriptor = self._descriptor(seat, action)
            self.game.step(action)
            self.history.append(int(action))
            self.seq += 1
            self._record_action(seat, descriptor, before, self.game.view(seat))
            return self.snapshot(seat)

    def summary(self) -> dict[str, Any]:
        with self._lock:
            over = self.game.is_over()
            winner = self.game.view(0).get("winner") if over else None
            return {
                "id": self.id,
                "mode": self.mode,
                "seq": self.seq,
                "is_over": over,
                "winner": winner,
                "seats": [seat.as_payload() for seat in self.seats],
                "created_at": self.created_at,
            }


class MatchRegistry:
    """Thread-safe, process-local match store.

    Skeleton scope: single process, in-memory. Multi-worker deployments need a
    shared store (Redis/Postgres) and sticky Socket.IO sessions; see docs.
    """

    def __init__(self, max_matches: int = 64) -> None:
        self._max_matches = max_matches
        self._matches: dict[str, Match] = {}
        self._lock = threading.RLock()

    def add(self, match: Match) -> Match:
        with self._lock:
            if len(self._matches) >= self._max_matches:
                raise MatchLimitReached(f"match limit ({self._max_matches}) reached")
            if match.id in self._matches:
                raise MatchLimitReached(f"match id collision: {match.id}")
            self._matches[match.id] = match
            return match

    def get(self, match_id: str) -> Match:
        with self._lock:
            try:
                return self._matches[match_id]
            except KeyError as exc:
                raise MatchNotFound(f"match {match_id!r} not found") from exc

    def delete(self, match_id: str) -> None:
        with self._lock:
            if self._matches.pop(match_id, None) is None:
                raise MatchNotFound(f"match {match_id!r} not found")

    def summaries(self) -> list[dict[str, Any]]:
        with self._lock:
            matches = list(self._matches.values())
        return [match.summary() for match in matches]

    def __len__(self) -> int:
        with self._lock:
            return len(self._matches)
