#!/usr/bin/env python3
"""Generate ``server/ct_arena/static/card-images.json`` from public TCGdex data.

Only *URLs* are stored; no card images are bundled or mirrored. Cards that TCGdex
does not know (ct-engine custom/fictional cards) are omitted and the UI falls back
to a text placeholder.

Requirements: network access and an installed ``ct_engine``. Run from the repo root:

    python scripts/gen_card_images.py
"""

from __future__ import annotations

import json
import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "server" / "ct_arena" / "static" / "card-images.json"
API = "https://api.tcgdex.net/v2/en"

#: Regulation marks used by the current Standard pool (G/H/I/J).
MARKS = ("G", "H", "I", "J")


def fetch(url: str) -> list[dict]:
    with urllib.request.urlopen(url, timeout=90) as response:
        return json.load(response)


def main() -> int:
    import ct_engine

    # Prefer the current Standard printings, then fall back to any printing.
    std: dict[str, str] = {}
    for mark in MARKS:
        for card in fetch(f"{API}/cards?regulationMark={mark}"):
            if card.get("image"):
                std.setdefault(card["name"], card["image"])

    everything: dict[str, str] = {}
    for card in fetch(f"{API}/cards"):
        if card.get("image"):
            everything.setdefault(card["name"], card["image"])

    engine_names = sorted({card["name"] for card in ct_engine.all_card_data()})
    images: dict[str, str] = {}
    missing: list[str] = []
    for name in engine_names:
        url = std.get(name) or everything.get(name)
        if not url:
            # "Basic Fire Energy" -> "Fire Energy" and similar wording variants.
            alias = re.sub(r"^Basic (.+) Energy$", r"\1 Energy", name)
            url = std.get(alias) or everything.get(alias)
        if url:
            images[name] = url
        else:
            missing.append(name)

    payload = {
        "source": "https://api.tcgdex.net/v2/en",
        "attribution": "Card image URLs point at TCGdex assets; no images are bundled.",
        "count": len(images),
        "images": images,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}: {len(images)} images, {len(missing)} missing")
    if missing:
        print("missing (custom/no TCGdex image):", ", ".join(missing))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
