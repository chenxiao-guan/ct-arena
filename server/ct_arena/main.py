"""ASGI entry point: FastAPI (REST) wrapped by Socket.IO.

    uvicorn ct_arena.main:app --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

from .api import create_app
from .settings import Settings
from .socketio_server import build_socket_app

settings = Settings.from_env()
api_app = create_app(settings)
app = build_socket_app(api_app, settings)

__all__ = ["api_app", "app", "settings"]
