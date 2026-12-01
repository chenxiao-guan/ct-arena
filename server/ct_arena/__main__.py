"""``python -m ct_arena`` entry point."""

from __future__ import annotations

import argparse
import sys

from . import __version__
from .settings import Settings


def main(argv: list[str] | None = None) -> int:
    settings = Settings.from_env()
    parser = argparse.ArgumentParser(prog="ct-arena", description="ct-arena server")
    parser.add_argument("--host", default=settings.host)
    parser.add_argument("--port", type=int, default=settings.port)
    parser.add_argument("--reload", action="store_true", help="reload on source changes")
    parser.add_argument(
        "--log-level",
        default=settings.log_level,
        choices=["critical", "error", "warning", "info", "debug", "trace"],
    )
    parser.add_argument("--version", action="version", version=f"ct-arena {__version__}")
    args = parser.parse_args(argv)

    try:
        import uvicorn
    except ImportError:  # pragma: no cover
        print("uvicorn is required: pip install 'ct-arena[dev]'", file=sys.stderr)
        return 1

    uvicorn.run(
        "ct_arena.main:app",
        host=args.host,
        port=args.port,
        reload=args.reload,
        log_level=args.log_level,
    )
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
