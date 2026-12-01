"""Socket.IO transport: real-time snapshots and action submission.

The Socket.IO app wraps the FastAPI app, so REST and Socket.IO share one process,
one registry and one engine. Events are intentionally thin aliases of the REST verbs.
"""

from __future__ import annotations

from typing import Any

import socketio
from fastapi import FastAPI
from starlette.types import ASGIApp

from . import PROTOCOL, __version__
from .errors import ArenaError
from .settings import Settings


def _error_payload(exc: Exception) -> dict[str, Any]:
    if isinstance(exc, ArenaError):
        return {"ok": False, "error": {"code": exc.code, "message": exc.message}}
    return {"ok": False, "error": {"code": "internal_error", "message": str(exc)}}


def build_socket_app(api_app: FastAPI, settings: Settings | None = None) -> ASGIApp:
    settings = settings or api_app.state.settings
    registry = api_app.state.registry
    sio = socketio.AsyncServer(
        async_mode="asgi",
        cors_allowed_origins=list(settings.cors_origins),
        logger=False,
        engineio_logger=False,
    )

    @sio.event
    async def connect(sid: str, environ: dict[str, Any], auth: Any = None) -> None:
        await sio.emit(
            "arena:hello",
            {"protocol": PROTOCOL, "server_version": __version__},
            to=sid,
        )

    @sio.event
    async def disconnect(sid: str) -> None:
        return None

    @sio.on("match:join")
    async def join_match(sid: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            match_id = str((data or {})["match_id"])
            seat = int((data or {})["seat"])
            match = registry.get(match_id)
            snapshot = match.snapshot(seat)
            await sio.enter_room(sid, _room(match.id))
            await sio.enter_room(sid, _seat_room(match.id, seat))
            await sio.emit("match:state", snapshot, to=sid)
            return {"ok": True, "match_id": match.id, "seat": seat}
        except Exception as exc:  # noqa: BLE001 - reported to the client
            payload = _error_payload(exc)
            await sio.emit("arena:error", payload["error"], to=sid)
            return payload

    @sio.on("match:view")
    async def view_match(sid: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            match_id = str((data or {})["match_id"])
            seat = int((data or {})["seat"])
            snapshot = registry.get(match_id).snapshot(seat)
            await sio.emit("match:state", snapshot, to=sid)
            return {"ok": True}
        except Exception as exc:  # noqa: BLE001
            payload = _error_payload(exc)
            await sio.emit("arena:error", payload["error"], to=sid)
            return payload

    @sio.on("match:action")
    async def submit(sid: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
        try:
            match_id = str((data or {})["match_id"])
            seat = int((data or {})["seat"])
            action = int((data or {})["action"])
            match = registry.get(match_id)
            snapshot = match.submit(seat, action)
            # The snapshot is private to the acting seat: never broadcast it to the room.
            await sio.emit(
                "match:state", snapshot, to=_seat_room(match.id, seat)
            )
            # Other seats only learn that the state moved and re-fetch their own view.
            await sio.emit(
                "match:update",
                {"match_id": match.id, "seq": snapshot["seq"]},
                room=_room(match.id),
                skip_sid=sid,
            )
            return {"ok": True, "seq": snapshot["seq"]}
        except Exception as exc:  # noqa: BLE001
            payload = _error_payload(exc)
            await sio.emit("arena:error", payload["error"], to=sid)
            return payload

    @sio.on("match:leave")
    async def leave_match(sid: str, data: dict[str, Any] | None = None) -> dict[str, Any]:
        match_id = str((data or {}).get("match_id", ""))
        seat = (data or {}).get("seat")
        if match_id:
            await sio.leave_room(sid, _room(match_id))
            if seat in (0, 1):
                await sio.leave_room(sid, _seat_room(match_id, seat))
        return {"ok": True}

    sio.registry = registry  # type: ignore[attr-defined]
    return socketio.ASGIApp(sio, other_asgi_app=api_app)


def _room(match_id: str) -> str:
    return f"match:{match_id}"


def _seat_room(match_id: str, seat: int) -> str:
    """Private room: snapshots carrying one seat's hidden zones go here only."""
    return f"match:{match_id}:seat:{seat}"
