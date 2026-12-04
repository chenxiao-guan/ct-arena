"""Unit tests for PTCGL decklist parsing and Trainer/Energy reprint fallback."""

from __future__ import annotations

import pytest
from ct_arena.api import create_app
from ct_arena.decks import EXAMPLE_DECKLIST, parse_decklist, parse_decklist_with_remaps
from ct_arena.errors import InvalidDeck
from fastapi.testclient import TestClient

ct_engine = pytest.importorskip("ct_engine")


def _card_id_by_name(name: str) -> int:
    for card in ct_engine.all_card_data():
        if card["name"] == name:
            return int(card["id"])
    raise AssertionError(f"card {name!r} not found in ct_engine")


def test_example_decklist_parses_without_remaps():
    card_ids, remapped = parse_decklist_with_remaps(EXAMPLE_DECKLIST)
    assert len(card_ids) == 60
    assert remapped == []


@pytest.mark.parametrize(
    "boss_line",
    [
        "2 Boss's Orders RCL 154",
        "2 Boss's Orders (Giovanni) RCL 154",
        "2 Boss's Orders (Lysandre) SHF 58",
        "2 Boss's Orders (Cyrus) BRS 132",
        "2 Boss's Orders PR-SW 251",
        "2 Boss's Orders RCL 154/192",
        "2 Boss's Orders PAL 172 PH",
        "2 Boss\u2019s Orders\uff08Giovanni\uff09 RCL 154",
    ],
)
def test_boss_orders_reprints_and_subtitles_fallback(boss_line: str):
    baseline = parse_decklist(EXAMPLE_DECKLIST)
    modified = EXAMPLE_DECKLIST.replace("2 Boss's Orders PAL 172", boss_line)

    card_ids, remapped = parse_decklist_with_remaps(modified)
    assert card_ids == baseline
    assert len(remapped) == 1
    assert remapped[0]["resolved_name"] == "Boss's Orders"
    assert remapped[0]["card_id"] == _card_id_by_name("Boss's Orders")
    assert remapped[0]["count"] == 2


@pytest.mark.parametrize(
    "prof_line",
    [
        "2 Professor's Research SSH 178",
        "2 Professor's Research (Professor Magnolia) SSH 178",
        "2 Professor's Research (Professor Oak) CEL 23",
        "2 Professor's Research (Professor Juniper) BRS 147",
        "2 Professor's Research (Professor Sada) SVI 189 PH",
        "2 Professor\u2019s Research\uff08Professor Turo\uff09 SVI 190 PH",
    ],
)
def test_professors_research_reprints_and_subtitles_fallback(prof_line: str):
    prof_id = _card_id_by_name("Professor's Research")
    modified = EXAMPLE_DECKLIST.replace("2 Boss's Orders PAL 172", prof_line)

    card_ids, remapped = parse_decklist_with_remaps(modified)
    assert len(card_ids) == 60
    assert card_ids.count(prof_id) == 2
    assert len(remapped) == 1
    assert remapped[0]["resolved_name"] == "Professor's Research"
    assert remapped[0]["card_id"] == prof_id


def test_mixed_boss_orders_printings_share_four_copy_limit():
    # 2 PAL 172 + 2 RCL 154 = 4 total (valid)
    valid_text = (
        EXAMPLE_DECKLIST.replace(
            "2 Boss's Orders PAL 172",
            "2 Boss's Orders PAL 172\n2 Boss's Orders (Giovanni) RCL 154",
        ).replace("7 Basic {R} Energy SVE 2", "5 Basic {R} Energy SVE 2")
    )
    card_ids, remapped = parse_decklist_with_remaps(valid_text)
    assert len(card_ids) == 60
    assert card_ids.count(_card_id_by_name("Boss's Orders")) == 4
    assert len(remapped) == 1

    # 2 PAL 172 + 3 RCL 154 = 5 total (invalid)
    invalid_text = (
        EXAMPLE_DECKLIST.replace(
            "2 Boss's Orders PAL 172",
            "2 Boss's Orders PAL 172\n3 Boss's Orders (Giovanni) RCL 154",
        ).replace("7 Basic {R} Energy SVE 2", "4 Basic {R} Energy SVE 2")
    )
    with pytest.raises(InvalidDeck, match="more than 4 copies of 'Boss's Orders'"):
        parse_decklist(invalid_text)


def test_mixed_professors_research_subtitles_share_four_copy_limit():
    # 2 Magnolia + 3 Oak = 5 total (invalid)
    invalid_text = (
        EXAMPLE_DECKLIST.replace(
            "2 Boss's Orders PAL 172",
            "2 Professor's Research (Professor Magnolia) SSH 178\n"
            "3 Professor's Research (Professor Oak) CEL 23",
        ).replace("7 Basic {R} Energy SVE 2", "4 Basic {R} Energy SVE 2")
    )
    with pytest.raises(InvalidDeck, match="more than 4 copies of 'Professor's Research'"):
        parse_decklist(invalid_text)


def test_multiple_trainer_reprints_in_one_decklist():
    baseline = parse_decklist(EXAMPLE_DECKLIST)
    modified = (
        EXAMPLE_DECKLIST.replace("4 Ultra Ball SVI 196", "4 Ultra Ball BRS 150")
        .replace("4 Rare Candy SVI 191", "4 Rare Candy SSH 180")
        .replace("2 Boss's Orders PAL 172", "2 Boss's Orders (Giovanni) RCL 154")
    )
    card_ids, remapped = parse_decklist_with_remaps(modified)
    assert card_ids == baseline
    assert [r["resolved_name"] for r in remapped] == [
        "Ultra Ball",
        "Rare Candy",
        "Boss's Orders",
    ]


@pytest.mark.parametrize(
    "energy_line",
    [
        "7 Basic {R} Energy 2",
        "7 Basic {R} Energy",
        "7 Fire Energy 2",
        "7 Fire Energy",
        "7 {R} Energy",
        "7 Basic Fire Energy",
    ],
)
def test_basic_energy_fallback_formats(energy_line: str):
    baseline = parse_decklist(EXAMPLE_DECKLIST)
    modified = EXAMPLE_DECKLIST.replace("7 Basic {R} Energy SVE 2", energy_line)
    card_ids, remapped = parse_decklist_with_remaps(modified)
    assert card_ids == baseline
    assert len(remapped) == 1
    assert remapped[0]["resolved_name"] == "Basic Fire Energy"


def test_special_energy_reprint_and_ace_spec_limit():
    # Prism Energy reprint from Black & White era (NXD 93)
    prism_id = _card_id_by_name("Prism Energy")
    valid_text = EXAMPLE_DECKLIST.replace(
        "7 Basic {R} Energy SVE 2",
        "5 Basic {R} Energy SVE 2\n2 Prism Energy NXD 93",
    )
    card_ids, remapped = parse_decklist_with_remaps(valid_text)
    assert len(card_ids) == 60
    assert card_ids.count(prism_id) == 2
    assert remapped[0]["resolved_name"] == "Prism Energy"

    # Second ACE SPEC via fallback must still be rejected (Prime Catcher + Legacy Energy)
    two_aces = EXAMPLE_DECKLIST.replace(
        "7 Basic {R} Energy SVE 2",
        "6 Basic {R} Energy SVE 2\n1 Legacy Energy TWM 167 PH",
    )
    with pytest.raises(InvalidDeck, match="at most 1 ACE SPEC"):
        parse_decklist(two_aces)


def test_pokemon_reprints_do_not_fallback():
    modified = EXAMPLE_DECKLIST.replace("3 Charmander OBF 26", "3 Charmander BRS 18")
    with pytest.raises(InvalidDeck, match="unknown card 'Charmander BRS 18'"):
        parse_decklist(modified)


def test_unknown_trainer_still_rejected():
    modified = EXAMPLE_DECKLIST.replace(
        "2 Boss's Orders PAL 172", "2 Totally Fake Supporter RCL 154"
    )
    with pytest.raises(InvalidDeck, match="unknown card 'Totally Fake Supporter RCL 154'"):
        parse_decklist(modified)


def test_parse_deck_api_reports_remapped_entries():
    client = TestClient(create_app())
    modified = EXAMPLE_DECKLIST.replace(
        "2 Boss's Orders PAL 172", "2 Boss's Orders (Giovanni) RCL 154"
    )
    response = client.post("/api/v1/decks/parse", json={"text": modified})
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["count"] == 60
    assert len(payload["card_ids"]) == 60
    assert payload["remapped"] == [
        {
            "line": 25,
            "original": "Boss's Orders (Giovanni) RCL 154",
            "resolved_name": "Boss's Orders",
            "card_id": _card_id_by_name("Boss's Orders"),
            "count": 2,
        }
    ]
