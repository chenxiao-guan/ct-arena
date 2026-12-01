"""Coin inference and battle log entry tests (engine-free)."""

from __future__ import annotations

from typing import Any

from ct_arena.battle_log import build_entries, infer_coin


def view(
    *,
    energy: int = 0,
    damage: int = 0,
    conditions: int = 0,
    opp_energy: int = 0,
    opp_damage: int = 0,
    opp_conditions: int = 0,
    active: int = 1,
) -> dict[str, Any]:
    def slot(energy_count: int, dmg: int, cond: int, card: int) -> dict[str, Any]:
        return {
            "occupied": True,
            "top_card_def": card,
            "energy_defs": [0] * energy_count,
            "damage": dmg,
            "conditions": cond,
        }

    return {
        "viewer": 0,
        "turn": 3,
        "my_active": slot(energy, damage, conditions, active),
        "my_bench": [],
        "opp_active": slot(opp_energy, opp_damage, opp_conditions, 2),
        "opp_bench": [],
        "events": [],
    }


def test_crushing_hammer_coin_from_energy_delta():
    cards = {352: {"name": "Crushing Hammer", "attacks": []}}
    descriptor = {"kind": "select_hand", "card_def": 352, "label": "Play Crushing Hammer"}

    heads = infer_coin(descriptor, view(opp_energy=2), view(opp_energy=1), cards)
    assert heads is not None and heads["result"] == "heads"

    tails = infer_coin(descriptor, view(opp_energy=2), view(opp_energy=2), cards)
    assert tails is not None and tails["result"] == "tails"


def test_coin_flip_condition_attack():
    cards = {
        9: {
            "name": "Titan ex",
            "attacks": [{"name": "Stun Slam", "damage": 90, "extra": "CoinFlipCondition(8)"}],
        }
    }
    descriptor = {"kind": "attack", "card_def": 9, "attack_index": 0, "label": "Use Stun Slam"}

    heads = infer_coin(descriptor, view(opp_conditions=0), view(opp_conditions=8), cards)
    assert heads is not None and heads["result"] == "heads"
    assert heads["inferred"] is True

    tails = infer_coin(descriptor, view(opp_conditions=0), view(opp_conditions=0), cards)
    assert tails is not None and tails["result"] == "tails"


def test_coin_flip_bonus_damage_and_multi_coin():
    bonus_cards = {
        2: {
            "name": "Frog",
            "attacks": [{"name": "Frog Hop", "damage": 30, "extra": "CoinFlipBonusDamage(60)"}],
        }
    }
    bonus = {"kind": "attack", "card_def": 2, "attack_index": 0}
    assert infer_coin(bonus, view(), view(opp_damage=90), bonus_cards)["result"] == "heads"
    assert infer_coin(bonus, view(), view(opp_damage=30), bonus_cards)["result"] == "tails"

    multi_cards = {
        3: {
            "name": "Multi",
            "attacks": [
                {
                    "name": "Stompy Stomp",
                    "damage": 20,
                    "extra": "MultiCoinDamage { flips: 2, per_heads: 20 }",
                }
            ],
        }
    }
    multi = {"kind": "attack", "card_def": 3, "attack_index": 0}
    result = infer_coin(multi, view(), view(opp_damage=40), multi_cards)
    assert result is not None and result["result"] == "heads" and result["heads"] == 2


def test_action_log_marks_hand_selection_private():
    descriptor = {"kind": "select_hand", "card_def": 352, "label": "Discard Crushing Hammer"}
    entries = build_entries(
        actor=0, seq=1, descriptor=descriptor, before=view(), after=view()
    )
    action = next(entry for entry in entries if entry["type"] == "action")
    assert action["visibility"] == "player"


def test_action_log_contains_action_and_events():
    before = view(opp_energy=1)
    after = view(opp_energy=1)
    after["events"] = [
        {"seq": 9, "turn": 3, "actor": 0, "kind": "TurnStarted", "card_def": 0, "value": 0,
         "slot": 255, "visibility": "Public"},
        {"seq": 10, "turn": 3, "actor": 0, "kind": "PrizeTaken", "card_def": 0, "value": 1,
         "slot": 255, "visibility": "Public"},
    ]
    entries = build_entries(
        actor=0,
        seq=1,
        descriptor={"index": 1, "kind": "attack", "label": "Use Stun Slam", "card_def": 0},
        before=before,
        after=after,
    )
    assert entries[0]["type"] == "action"
    assert any(entry["type"] == "event" for entry in entries)
