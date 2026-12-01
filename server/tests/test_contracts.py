"""Contract schema / fixture / prompt-table consistency tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from ct_arena.twinleaf.prompts import PENDING_KIND_TO_PROMPT

from tests.contract_utils import FIXTURE_DIR, SCHEMA_DIR, load_schema, validate

ROOT = Path(__file__).resolve().parents[2]
PROMPT_KINDS = ROOT / "contracts" / "ct-ui" / "1" / "prompt-kinds.json"

FIXTURES = {
    "snapshot.initial.seat0.json": "ui-snapshot",
    "snapshot.midgame.seat1.json": "ui-snapshot",
    "event-log.midgame.seat1.json": "event-log",
    "ui-action.initial.json": "ui-action",
    "twinleaf-state.midgame.seat1.json": "twinleaf-state",
}


@pytest.mark.parametrize("stem", ["ui-action", "ui-snapshot", "event-log", "twinleaf-state"])
def test_schemas_are_valid_draft_2020_12(stem: str) -> None:
    load_schema(stem)  # validator() runs check_schema


@pytest.mark.parametrize(("name", "schema"), FIXTURES.items())
def test_golden_fixture_matches_schema(name: str, schema: str) -> None:
    path = FIXTURE_DIR / name
    assert path.exists(), f"missing fixture {name}; run scripts/gen_contract_fixtures.py"
    payload = json.loads(path.read_text(encoding="utf-8"))
    validate(schema, payload)


def test_prompt_kinds_table_matches_contract() -> None:
    data = json.loads(PROMPT_KINDS.read_text(encoding="utf-8"))
    from_contract = {int(entry["code"]): entry["prompt"] for entry in data["kinds"]}
    assert from_contract == PENDING_KIND_TO_PROMPT


def test_schema_ids_are_unique_and_versioned() -> None:
    ids = []
    for path in SCHEMA_DIR.glob("*.schema.json"):
        schema = json.loads(path.read_text(encoding="utf-8"))
        assert schema["$schema"].endswith("2020-12/schema")
        assert "/ct-ui/1/" in schema["$id"]
        ids.append(schema["$id"])
    assert len(ids) == len(set(ids))
