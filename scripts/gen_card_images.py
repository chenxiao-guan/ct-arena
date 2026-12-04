#!/usr/bin/env python3
"""Generate ``server/ct_arena/static/card-images.json`` from public TCGdex data.

Only *URLs* are stored; no card images are bundled or mirrored. Cards that TCGdex
does not know (ct-engine custom/fictional cards) are omitted and the UI falls back
to a text placeholder.

Requirements: network access and an installed ``ct_engine``. Run from the repo root:

    python scripts/gen_card_images.py
"""

from __future__ import annotations

import argparse
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor, as_completed
import json
import re
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "server" / "ct_arena" / "static" / "card-images.json"
API = "https://api.tcgdex.net/v2/en"

#: Regulation marks used by the current Standard pool (G/H/I/J).
MARKS = ("G", "H", "I", "J")

#: Engine energy_type enum -> TCGdex type string.
ENERGY_TYPE_NAME = {
    0: "Grass",
    1: "Fire",
    2: "Water",
    3: "Lightning",
    4: "Psychic",
    5: "Fighting",
    6: "Darkness",
    7: "Metal",
    8: "Dragon",
    9: "Colorless",
}


def fetch(url: str) -> object:
    with urllib.request.urlopen(url, timeout=90) as response:
        return json.load(response)


def _norm_attack(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", name.lower())


def _local_num(local_id: str) -> int:
    m = re.match(r"(\d+)", str(local_id or ""))
    return int(m.group(1)) if m else 99999


def _score_candidate(engine_card: dict, detail: dict) -> int:
    score = 0
    eng_atks = [_norm_attack(a["name"]) for a in engine_card.get("attacks", []) if a.get("name")]
    det_atks = [_norm_attack(a["name"]) for a in detail.get("attacks", []) if a.get("name")]
    if eng_atks and det_atks:
        if eng_atks == det_atks:
            score += 120
        elif set(eng_atks) == set(det_atks):
            score += 100
        else:
            overlap = len(set(eng_atks) & set(det_atks))
            score += overlap * 35
    if engine_card.get("hp") and detail.get("hp") == engine_card.get("hp"):
        score += 25
    eng_type = ENERGY_TYPE_NAME.get(engine_card.get("energy_type"))
    if eng_type and eng_type in (detail.get("types") or []):
        score += 15
    if detail.get("regulationMark") in MARKS:
        score += 5
    return score


def resolve_by_id(
    engine_cards: list[dict],
    std_candidates: dict[str, list[dict]],
    all_candidates: dict[str, list[dict]],
    default_images: dict[str, str],
    *,
    all_dups: bool = False,
) -> dict[str, str]:
    """Match duplicate-name Pokémon cards to their exact printing by attacks/HP/type."""
    by_name: dict[str, list[dict]] = defaultdict(list)
    for c in engine_cards:
        if c.get("kind") == 0:
            by_name[c["name"]].append(c)

    target_ids: set[int] = set()
    if all_dups:
        for cs in by_name.values():
            if len(cs) > 1:
                target_ids.update(int(c["id"]) for c in cs)
    else:
        from ct_arena.decks import builtin_deck_index, resolve_deck

        deck_ids: set[int] = set()
        for deck_name in builtin_deck_index():
            deck_ids.update(resolve_deck(deck_name))
        for name, cs in by_name.items():
            if len(cs) > 1 and (
                any(int(c["id"]) in deck_ids for c in cs) or name.endswith(" ex")
            ):
                target_ids.update(int(c["id"]) for c in cs)

    target_names = sorted({c["name"] for c in engine_cards if int(c["id"]) in target_ids})
    # Collect unique TCGdex card IDs to inspect (prefer Standard printings, cap per name).
    tcg_ids: list[str] = []
    name_to_tcg: dict[str, list[str]] = {}
    for name in target_names:
        cands = std_candidates.get(name) or all_candidates.get(name) or []
        # Dedupe and sort so regular printings (lower localId) come first.
        seen_ids: set[str] = set()
        ordered = []
        for item in sorted(cands, key=lambda x: (_local_num(x.get("localId", "")), x.get("id", ""))):
            tid = item.get("id")
            if tid and tid not in seen_ids and item.get("image"):
                seen_ids.add(tid)
                ordered.append(tid)
        # Most Pokémon have <= 12 Standard printings; cap at 16 to keep fetches fast.
        picked = ordered[:16]
        name_to_tcg[name] = picked
        tcg_ids.extend(picked)

    details: dict[str, dict] = {}
    if tcg_ids:
        print(f"fetching {len(tcg_ids)} TCGdex card details for {len(target_names)} duplicate-name Pokémon…")
        def _load(tid: str) -> tuple[str, dict | None]:
            try:
                data = fetch(f"{API}/cards/{tid}")
                return tid, data if isinstance(data, dict) else None
            except Exception:
                return tid, None

        with ThreadPoolExecutor(max_workers=16) as pool:
            futs = [pool.submit(_load, tid) for tid in tcg_ids]
            for fut in as_completed(futs):
                tid, data = fut.result()
                if data:
                    details[tid] = data

    by_id: dict[str, str] = {}
    for c in engine_cards:
        cid = int(c["id"])
        if cid not in target_ids:
            continue
        name = c["name"]
        best_url = None
        best_key = (-1, 0)
        for tid in name_to_tcg.get(name, []):
            det = details.get(tid)
            if not det or not det.get("image"):
                continue
            sc = _score_candidate(c, det)
            # Break ties by preferring lower localId (regular printing over full-art/gold).
            key = (sc, -_local_num(det.get("localId", "")))
            if key > best_key:
                best_key = key
                best_url = det["image"]
        if best_url and best_key[0] >= 40 and best_url != default_images.get(name):
            by_id[str(cid)] = best_url
    return dict(sorted(by_id.items(), key=lambda kv: int(kv[0])))


def main() -> int:
    import ct_engine

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--all-dups", action="store_true", help="Resolve all duplicate-name Pokémon (slower)")
    args = parser.parse_args()

    # Prefer the current Standard printings, then fall back to any printing.
    std: dict[str, str] = {}
    std_candidates: dict[str, list[dict]] = defaultdict(list)
    for mark in MARKS:
        for card in fetch(f"{API}/cards?regulationMark={mark}"):
            if card.get("image"):
                std.setdefault(card["name"], card["image"])
                std_candidates[card["name"]].append(card)

    everything: dict[str, str] = {}
    all_candidates: dict[str, list[dict]] = defaultdict(list)
    for card in fetch(f"{API}/cards"):
        if card.get("image"):
            everything.setdefault(card["name"], card["image"])
            all_candidates[card["name"]].append(card)

    engine_cards = list(ct_engine.all_card_data())
    engine_names = sorted({card["name"] for card in engine_cards})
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

    by_id = resolve_by_id(engine_cards, std_candidates, all_candidates, images, all_dups=args.all_dups)

    payload = {
        "source": "https://api.tcgdex.net/v2/en",
        "attribution": "Card image URLs point at TCGdex assets; no images are bundled.",
        "count": len(images),
        "by_id_count": len(by_id),
        "images": images,
        "by_id": by_id,
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"wrote {OUT.relative_to(ROOT)}: {len(images)} images, {len(by_id)} by_id overrides, {len(missing)} missing")
    if missing:
        print("missing (custom/no TCGdex image):", ", ".join(missing))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
