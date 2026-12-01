"""Engine ``pending_kind`` code -> Twinleaf prompt type.

Codes mirror ``pending_step_code`` in ct-engine ``core/src/obs.rs`` (0 = no pending
step, 1..=28 correspond to ``PendingStep`` variants). The canonical machine-readable
copy lives in ``contracts/ct-ui/1/prompt-kinds.json`` and a test keeps them in sync.
"""

from __future__ import annotations

PENDING_KIND_TO_PROMPT: dict[int, str] = {
    0: "None",
    1: "ChooseActive",
    2: "ChooseBench",
    3: "Mulligan",
    4: "DiscardCards",
    5: "DrawCards",
    6: "DrawUpTo",
    7: "ShuffleDeck",
    8: "ShuffleHandAndDraw",
    9: "BottomHandAndDraw",
    10: "DiscardHandAndDraw",
    11: "SearchDeck",
    12: "SearchDiscard",
    13: "LookTopDeck",
    14: "SearchTopDeck",
    15: "GustSwitch",
    16: "ChooseOwnSlot",
    17: "RareCandyChooseStage2",
    18: "PlaceDamageCounters",
    19: "MoveDamageTarget",
    20: "DiscardBasicEnergyFromPlay",
    21: "DealAccumulatedDamage",
    22: "SnipeChooseTarget",
    23: "DiscardRetreatEnergy",
    24: "DiscardBenchToLimit",
    25: "ChoosePrizes",
    26: "PromoteActive",
    27: "RunCheckState",
    28: "FinishEndTurn",
}

#: Prompt types that the skeleton can render as a simple confirm/select sheet.
INTERACTIVE_PROMPTS = frozenset(PENDING_KIND_TO_PROMPT) - {0, 27, 28}


def prompt_name(pending_kind: int) -> str | None:
    """Return the prompt type for a code, or ``None`` when there is nothing to ask."""
    name = PENDING_KIND_TO_PROMPT.get(int(pending_kind))
    if name in (None, "None"):
        return None
    return name
