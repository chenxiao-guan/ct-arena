"""Card art proxy: fetch public TCGdex art once, then serve it from local disk.

The browser never talks to the card CDN directly, so clients whose network blocks or
throttles ``assets.tcgdex.net`` still get card art. Images are *cached*, never vendored:
nothing is committed to the repository and nothing ships in the wheel. The cache is a
plain directory of ``.webp`` files that can be deleted at any time.
"""

from __future__ import annotations

import logging
import threading
import urllib.error
import urllib.request
from pathlib import Path, PurePosixPath
from urllib.parse import urlsplit

from . import __version__
from .cards import card_by_id, image_map

logger = logging.getLogger(__name__)

#: Supported art sizes: ``low`` for tiles, ``high`` for the preview modal.
SIZES: tuple[str, ...] = ("low", "high")

DEFAULT_TIMEOUT = 20.0
MAX_BYTES = 8 * 1024 * 1024
_HEADERS = {"User-Agent": f"ct-arena/{__version__} (+https://github.com/chenxiao-guan/ct-arena)"}
_IMAGE_MAGIC = (b"RIFF", b"\x89PNG", b"GIF8")

_LOCKS: dict[Path, threading.Lock] = {}
_LOCKS_GUARD = threading.Lock()


def source_url(card_id: int, size: str) -> str | None:
    """Public CDN URL for one card image, or ``None`` when TCGdex has no art."""
    if size not in SIZES:
        raise ValueError(f"unknown image size {size!r}; expected one of {', '.join(SIZES)}")
    card = card_by_id().get(int(card_id)) or {}
    base = card.get("image_source") or image_map().get(card.get("name") or "")
    if not base:
        return None
    return f"{base.rstrip('/')}/{size}.webp"


def cache_path(cache_dir: Path | str, url: str) -> Path:
    """``.../en/sv/sv03/230/low.webp`` -> ``<cache>/en_sv_sv03_230_low.webp``."""
    parts = [part for part in PurePosixPath(urlsplit(url).path).parts if part not in ("", "/")]
    return Path(cache_dir) / ("_".join(parts) or "image.webp")


def load(card_id: int, size: str, cache_dir: Path | str) -> Path | None:
    """Return a local file for the card image, downloading it on first use.

    ``None`` means "no art available" (unknown card, custom card, or upstream failure);
    callers turn that into a 404 so the UI can fall back to a text tile.
    """
    url = source_url(card_id, size)
    if url is None:
        return None
    dest = cache_path(cache_dir, url)
    if _is_cached(dest):
        return dest
    with _lock_for(dest):
        if _is_cached(dest):
            return dest
        try:
            payload = _download(url)
        except (urllib.error.URLError, OSError, ValueError) as exc:
            logger.warning("card image unavailable: %s (%s)", url, exc)
            return None
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(dest.name + ".part")
        tmp.write_bytes(payload)
        tmp.replace(dest)
        logger.debug("cached card image %s (%d bytes)", url, len(payload))
        return dest


def clear_cache(cache_dir: Path | str) -> int:
    """Delete cached images (regenerate the URL map after a cache purge)."""
    removed = 0
    for path in sorted(Path(cache_dir).glob("*.webp")):
        path.unlink(missing_ok=True)
        removed += 1
    return removed


def _is_cached(dest: Path) -> bool:
    try:
        return dest.is_file() and dest.stat().st_size > 0
    except OSError:  # pragma: no cover - race with an external purge
        return False


def _lock_for(dest: Path) -> threading.Lock:
    with _LOCKS_GUARD:
        lock = _LOCKS.get(dest)
        if lock is None:
            lock = _LOCKS[dest] = threading.Lock()
        return lock


def _download(url: str) -> bytes:
    request = urllib.request.Request(url, headers=_HEADERS)
    with urllib.request.urlopen(request, timeout=DEFAULT_TIMEOUT) as response:
        content_type = response.headers.get("content-type", "")
        if not content_type.startswith("image/"):
            raise ValueError(f"unexpected content-type {content_type!r}")
        payload = response.read(MAX_BYTES + 1)
    if len(payload) > MAX_BYTES:
        raise ValueError(f"image larger than {MAX_BYTES} bytes")
    if not payload.startswith(_IMAGE_MAGIC):
        raise ValueError("response body is not an image")
    return payload
