"""Runtime configuration, sourced from environment variables with safe defaults."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _env_bool(name: str, default: bool = False) -> bool:
    raw = os.environ.get(name)
    if raw is None:
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


def _env_int(name: str, default: int) -> int:
    raw = os.environ.get(name)
    if raw is None:
        return default
    try:
        return int(raw)
    except ValueError:
        return default


def _env_list(name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    raw = os.environ.get(name)
    if not raw:
        return default
    return tuple(item.strip() for item in raw.split(",") if item.strip())


@dataclass(frozen=True)
class Settings:
    """Server settings.

    The omniscient/oracle view is opt-in: leaking both players' hidden zones must
    never be the default, so the route returns 403 unless explicitly enabled.
    """

    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: tuple[str, ...] = ("*",)
    allow_omniscient: bool = False
    max_matches: int = 64
    log_level: str = "info"
    image_proxy: bool = True
    image_cache_dir: str = "~/.cache/ct-arena/card-images"
    extra: dict[str, str] = field(default_factory=dict)

    @classmethod
    def from_env(cls) -> Settings:
        return cls(
            host=os.environ.get("CT_ARENA_HOST", "127.0.0.1"),
            port=_env_int("CT_ARENA_PORT", 8000),
            cors_origins=_env_list("CT_ARENA_CORS_ORIGINS", ("*",)),
            allow_omniscient=_env_bool("CT_ARENA_ALLOW_OMNISCIENT", False),
            max_matches=_env_int("CT_ARENA_MAX_MATCHES", 64),
            log_level=os.environ.get("CT_ARENA_LOG_LEVEL", "info"),
            image_proxy=_env_bool("CT_ARENA_IMAGE_PROXY", True),
            image_cache_dir=os.environ.get("CT_ARENA_IMAGE_CACHE", "~/.cache/ct-arena/card-images"),
        )

    def image_cache_path(self) -> Path:
        """Expanded cache directory for proxied card art."""
        return Path(self.image_cache_dir).expanduser()
