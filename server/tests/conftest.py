from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Allow `pytest` from a fresh checkout without an editable install.
SERVER_ROOT = Path(__file__).resolve().parents[1]
if str(SERVER_ROOT) not in sys.path:
    sys.path.insert(0, str(SERVER_ROOT))

from ct_arena.agents import default_registry  # noqa: E402
from ct_arena.api import create_app  # noqa: E402
from ct_arena.settings import Settings  # noqa: E402

from tests.fakes import FakeGame  # noqa: E402

CARDS = ["c"] * 60  # explicit 60-card deck; avoids importing ct_engine


@pytest.fixture()
def app():
    return create_app(
        Settings(allow_omniscient=False),
        game_factory=FakeGame,
        agents=default_registry(),
    )


@pytest.fixture()
def client(app):
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def oracle_client():
    app = create_app(
        Settings(allow_omniscient=True),
        game_factory=FakeGame,
        agents=default_registry(),
    )
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture()
def match_id(client) -> str:
    response = client.post(
        "/api/v1/matches",
        json={"p0_deck": CARDS, "p1_deck": CARDS, "seed": 1},
    )
    assert response.status_code == 201, response.text
    return response.json()["match_id"]
