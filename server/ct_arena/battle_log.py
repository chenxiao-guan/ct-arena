"""Battle log enrichment.

The engine event log records turn/attack/KO/prize/shuffle events but not coin
flips. This module records every submitted action with its semantic descriptor,
then *infers* coin results from public before/after state changes for a small set
of known cards (Crushing Hammer, Pokémon Catcher, Energy Sticker and coin-flip
attack extras). Inferred entries are marked ``inferred: true`` so the UI never
presents them as engine truth.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

from .cards import card_by_id

_EVENT_LABELS = {
    "TurnStarted": "回合开始",
    "PokemonKO": "宝可梦昏厥",
    "PrizeTaken": "获得奖赏卡",
    "DeckShuffled": "洗牌",
    "GameFinished": "对局结束",
}

_WINNER_LABELS = {0: "Player 0 获胜", 1: "Player 1 获胜", 2: "平局", 3: "需要突然死亡"}


def find_descriptor(actions: Sequence[Mapping[str, Any]] | None, index: int) -> dict[str, Any]:
    for action in actions or []:
        if int(action.get("index", -1)) == int(index):
            return dict(action)
    return {"index": int(index), "kind": "engine_index", "label": f"Action {index}"}


def _slots(view: Mapping[str, Any], prefix: str) -> list[Mapping[str, Any]]:
    slots = [view.get(f"{prefix}_active") or {}, *(view.get(f"{prefix}_bench") or [])]
    return [slot for slot in slots if isinstance(slot, Mapping)]


def _energy_count(view: Mapping[str, Any], prefix: str) -> int:
    return sum(len(slot.get("energy_defs") or []) for slot in _slots(view, prefix))


def _damage(view: Mapping[str, Any], prefix: str) -> int:
    return sum(int(slot.get("damage") or 0) for slot in _slots(view, prefix))


def _conditions(view: Mapping[str, Any], prefix: str) -> int:
    return sum(int(slot.get("conditions") or 0) for slot in _slots(view, prefix))


def _active_signature(view: Mapping[str, Any], prefix: str) -> tuple:
    active = view.get(f"{prefix}_active") or {}
    bench = view.get(f"{prefix}_bench") or []
    return (
        int(active.get("top_card_def") or 0),
        tuple(int(slot.get("top_card_def") or 0) for slot in bench),
    )


def _parse_extra(extra: str) -> tuple[str, tuple[int, ...]]:
    extra = extra or ""
    name = extra.split("(")[0].split(" ")[0].strip()
    numbers = tuple(int(n) for n in re.findall(r"\d+", extra))
    return name, numbers


def _cards() -> dict[int, dict[str, Any]]:
    """Card metadata when the engine is installed; empty for engine-free tests."""
    try:
        return card_by_id()
    except Exception:  # noqa: BLE001 - logging must not fail without the wheel
        return {}


def _coin(result: str, detail: str, **extra: Any) -> dict[str, Any]:
    entry = {"result": result, "inferred": True, "detail": detail}
    entry.update(extra)
    return entry


def _infer_attack_coin(
    card: Mapping[str, Any], descriptor: Mapping[str, Any], before: Mapping[str, Any], after: Mapping[str, Any]
) -> dict[str, Any] | None:
    attacks = card.get("attacks") or []
    attack_index = int(descriptor.get("attack_index") or 0)
    if attack_index >= len(attacks):
        return None
    attack = attacks[attack_index]
    kind, numbers = _parse_extra(str(attack.get("extra", "")))
    before_damage = _damage(before, "opp")
    after_damage = _damage(after, "opp")
    dealt = after_damage - before_damage
    base = int(attack.get("damage") or 0)

    if kind == "CoinFlipCondition":
        mask = numbers[0] if numbers else 0
        before_conditions = _conditions(before, "opp")
        after_conditions = _conditions(after, "opp")
        if after_conditions & ~before_conditions & mask:
            return _coin("heads", f"对手获得状态（mask {mask}）")
        if before_conditions & mask:
            return _coin("unknown", "对手已有该状态，无法从状态变化判断")
        return _coin("tails", "对手未获得状态")

    if kind == "CoinFlipOrNothing":
        if dealt > 0:
            return _coin("heads", f"造成 {dealt} 点伤害")
        if dealt == 0:
            return _coin("tails", "未造成伤害")
        return _coin("unknown", "伤害变化异常")

    if kind == "CoinFlipBonusDamage":
        bonus = numbers[0] if numbers else 0
        if dealt >= base + bonus:
            return _coin("heads", f"伤害 {dealt}（基础 {base} + 加成 {bonus}）")
        if dealt == base:
            return _coin("tails", f"伤害 {dealt}（仅基础伤害）")
        return _coin("unknown", f"伤害 {dealt}，与基础/加成不匹配")

    if kind == "MultiCoinDamage":
        flips = numbers[0] if numbers else 0
        per_heads = numbers[1] if len(numbers) > 1 else 0
        if per_heads and dealt % per_heads == 0:
            heads = dealt // per_heads
            if 0 <= heads <= flips:
                return _coin(
                    "heads" if heads else "tails",
                    f"{heads}/{flips} 次正面",
                    heads=heads,
                    flips=flips,
                )
        return _coin("unknown", f"伤害 {dealt}，无法反推正面次数")

    if kind == "FlipUntilTailsDamage":
        per_heads = numbers[0] if numbers else 0
        if per_heads and dealt % per_heads == 0:
            heads = dealt // per_heads
            return _coin("heads", f"连续 {heads} 次正面后反面", heads=heads)
        return _coin("unknown", f"伤害 {dealt}，无法反推正面次数")

    return None


def infer_coin(
    descriptor: Mapping[str, Any],
    before: Mapping[str, Any],
    after: Mapping[str, Any],
    cards: Mapping[int, Mapping[str, Any]] | None = None,
) -> dict[str, Any] | None:
    """Infer a coin result from public state changes, or ``None`` if not applicable."""
    cards = cards if cards is not None else _cards()
    card_def = descriptor.get("card_def")
    card = cards.get(int(card_def)) if card_def else None
    if not card:
        return None
    name = card.get("name", "")

    if descriptor.get("kind") == "attack":
        return _infer_attack_coin(card, descriptor, before, after)

    if name == "Crushing Hammer":
        before_energy = _energy_count(before, "opp")
        after_energy = _energy_count(after, "opp")
        if before_energy == 0:
            return _coin("unknown", "对手场上没有能量")
        if after_energy < before_energy:
            return _coin("heads", f"对手能量 {before_energy} → {after_energy}")
        return _coin("tails", f"对手能量保持 {before_energy}")

    if name == "Pokémon Catcher":
        before_sig = _active_signature(before, "opp")
        after_sig = _active_signature(after, "opp")
        if before_sig != after_sig:
            return _coin("heads", "对手战斗场被替换")
        return _coin("tails", "对手战斗场未变化")

    if name == "Energy Sticker":
        before_energy = _energy_count(before, "my")
        after_energy = _energy_count(after, "my")
        if after_energy > before_energy:
            return _coin("heads", f"己方能量 {before_energy} → {after_energy}")
        return _coin("tails", f"己方能量保持 {before_energy}")

    return None


def _event_entry(event: Mapping[str, Any]) -> dict[str, Any] | None:
    kind = str(event.get("kind", ""))
    if kind in ("ActionTaken", "AttackUsed"):
        return None
    label = _EVENT_LABELS.get(kind, kind)
    entry: dict[str, Any] = {
        "type": "event",
        "event": kind,
        "turn": int(event.get("turn", 0)),
        "seat": int(event.get("actor", 0)),
        "text": label,
        "visibility": "public",
    }
    card_def = int(event.get("card_def") or 0)
    if card_def:
        card = _cards().get(card_def)
        if card:
            entry["card"] = card.get("name")
    visibility = event.get("visibility")
    if isinstance(visibility, Mapping) and "PlayerOnly" in visibility:
        entry["visibility"] = "player"
        entry["seat"] = int(visibility["PlayerOnly"])
    if kind == "PrizeTaken":
        entry["text"] = f"{label}（{int(event.get('value', 0))} 张）"
    if kind == "GameFinished":
        entry["text"] = _WINNER_LABELS.get(int(event.get("value", 0)), label)
    return entry


def build_entries(
    *,
    actor: int,
    seq: int,
    descriptor: Mapping[str, Any],
    before: Mapping[str, Any],
    after: Mapping[str, Any],
) -> list[dict[str, Any]]:
    """Build log entries for one submitted action."""
    entries: list[dict[str, Any]] = []
    action_index = int(descriptor.get("index", -1))
    before_seq = max((int(e.get("seq", -1)) for e in before.get("events", [])), default=-1)
    new_events = [e for e in after.get("events", []) if int(e.get("seq", -1)) > before_seq]

    action_event = next(
        (
            e
            for e in new_events
            if e.get("kind") in ("ActionTaken", "AttackUsed") and int(e.get("value", -1)) == action_index
        ),
        None,
    )
    private = False
    if action_event is not None:
        visibility = action_event.get("visibility")
        private = isinstance(visibility, Mapping) and "PlayerOnly" in visibility
    elif descriptor.get("kind") == "select_hand":
        # Setup/discard selections usually reveal a hidden card; don't leak them.
        private = not str(descriptor.get("label", "")).startswith(("Play", "Bench", "Attach"))

    card_def = int(descriptor.get("card_def") or 0)
    card = _cards().get(card_def) if card_def else None
    entries.append(
        {
            "type": "action",
            "seq": seq,
            "turn": int(before.get("turn", 0)),
            "seat": actor,
            "kind": descriptor.get("kind", "engine_index"),
            "label": descriptor.get("label", f"Action {action_index}"),
            "card": card.get("name") if card else None,
            "card_def": card_def or None,
            "visibility": "player" if private else "public",
        }
    )

    if not private:
        coin = infer_coin(descriptor, before, after)
        if coin:
            entries.append(
                {
                    "type": "coin",
                    "seq": seq,
                    "turn": int(before.get("turn", 0)),
                    "seat": actor,
                    "visibility": "public",
                    **coin,
                }
            )
        dealt = _damage(after, "opp") - _damage(before, "opp")
        if dealt > 0:
            entries.append(
                {
                    "type": "note",
                    "seq": seq,
                    "turn": int(before.get("turn", 0)),
                    "seat": actor,
                    "text": f"对手场上受到 {dealt} 点伤害",
                    "visibility": "public",
                }
            )
        enemy_energy = _energy_count(after, "opp") - _energy_count(before, "opp")
        if enemy_energy:
            entries.append(
                {
                    "type": "note",
                    "seq": seq,
                    "turn": int(before.get("turn", 0)),
                    "seat": actor,
                    "text": f"对手场上能量变化 {enemy_energy:+d}",
                    "visibility": "public",
                }
            )

    for event in new_events:
        if event is action_event:
            continue
        entry = _event_entry(event)
        if entry:
            entries.append(entry)
    return entries
