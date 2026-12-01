"""Shared JSON Schema validation helpers for golden fixtures and API output."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

ROOT = Path(__file__).resolve().parents[2]
SCHEMA_DIR = ROOT / "contracts" / "ct-ui" / "1" / "schema"
FIXTURE_DIR = ROOT / "contracts" / "ct-ui" / "1" / "fixtures"

SCHEMA_NAMES = ("ui-action", "ui-snapshot", "event-log", "twinleaf-state")


def load_schema(name: str) -> dict[str, Any]:
    stem = name.removesuffix(".schema.json").removesuffix(".json")
    return json.loads((SCHEMA_DIR / f"{stem}.schema.json").read_text(encoding="utf-8"))


def _registry() -> Registry:
    resources = []
    for stem in SCHEMA_NAMES:
        path = SCHEMA_DIR / f"{stem}.schema.json"
        if not path.exists():
            continue
        schema = json.loads(path.read_text(encoding="utf-8"))
        resources.append((schema["$id"], Resource.from_contents(schema)))
    return Registry().with_resources(resources)


def validator(name: str) -> Draft202012Validator:
    schema = load_schema(name)
    Draft202012Validator.check_schema(schema)
    return Draft202012Validator(schema, registry=_registry())


def validate(name: str, payload: dict[str, Any]) -> None:
    validator(name).validate(payload)
