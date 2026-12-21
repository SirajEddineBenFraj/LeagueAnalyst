import json
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest
from starlette.testclient import TestClient

from league_analyst.domain.draft import Role
from league_analyst.domain.items import Item
from league_analyst.infrastructure.pro_builds import ProBuilds
from league_analyst.infrastructure.ranked_builds import RankedBuilds
from league_analyst.interface.workspace import Workspace
from tests.interface.test_web import OWN, client, workspace

__all__ = ["client", "workspace"]

ITEMS = {1: Item(1, "Rod", 400, upgrades=True), 2: Item(2, "Staff", 3000, (1,))}


def bought(*ids: int, share: float = 0.5) -> dict[str, Any]:
    return {"ids": list(ids), "play": 100, "win": 55, "pick_rate": share}


def opgg() -> Mock:
    """One answer gives single choices, and the other gives lists of them."""
    runes = {
        "primary_page_id": 8100, "primary_rune_ids": [8112], "secondary_page_id": 8200,
        "secondary_rune_ids": [8226], "stat_mod_ids": [5008], "play": 9, "win": 5,
    }  # fmt: skip
    shared = {"summary": {"average_stats": {"play": 5000, "win_rate": 0.51}}}
    usual = {
        **shared, "core_items": bought(2, 2, 2), "boots": bought(1), "starter_items": bought(1),
        "last_items": [bought(2, share=0.2)], "fourth_items": [bought(2)], "runes": runes,
        "skills": {"order": ["Q", "W"]}, "skill_masteries": {"ids": ["Q", "W", "E"]},
        "strong_counters": [{"champion_name": "Jax", "play": 50, "win_rate": 0.54}],
        "weak_counters": [{"champion_name": "Sett", "play": 50, "win_rate": 0.6}],
    }  # fmt: skip
    matchup = {
        **shared, "core_items": [bought(2, 2, 2)], "starter_items": [bought(1), bought(2)],
        "last_items": [bought(2, share=0.8)], "runes": [runes],
        "single_items": [{"depth": 1, "items": []}, {"depth": 4, "items": [bought(2)]}],
        "lane_advantage_champion": "Gnar", "lane_solo_kill_advantage_champion": "EVEN",
    }  # fmt: skip
    top = {"champion": "Gnar", "play": 9, "win_rate": 0.5, "pick_rate": 0.1, "ban_rate": 0.2}
    others: dict[str, list[Any]] = {role: [] for role in ("jungle", "mid", "adc", "support")}
    tiers = {"positions": {"top": [top | {"tier": 1, "rank": 1, "rank_prev": 3}], **others}}

    def ask(tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if tool == "lol_list_lane_meta_champions":
            return {"data": tiers}
        return {"data": matchup if "opponent_champion" in arguments else usual}

    return Mock(ask=ask)


def row(**changes: str) -> dict[str, str]:
    base = {
        "champion": "Gnar", "items": "Staff;Rod;Unknown Item;", "role": "Top", "won": "Yes",
        "rune": "Fleet Footwork", "player": "Someone (Real Name)", "team": "A", "against": "B",
        "at": "2026-12-01 10:00:00",
    }  # fmt: skip
    return base | changes


def test_reads_both_shapes_of_build() -> None:
    builds = RankedBuilds(opgg())
    usual, matchup = builds.usual("Gnar", Role.TOP), builds.against("Gnar", Role.TOP, "Jax")
    assert usual.cores[0].ids == matchup.cores[0].ids == (2, 2, 2)
    assert (usual.games, matchup.games, matchup.win_rate) == (5000, 200, 0.55)
    assert usual.bad_against[0].win_rate == pytest.approx(0.4)
    assert (matchup.lane_winner, matchup.solo_kill_winner) == ("Gnar", None)
    assert matchup.slots[0][0].ids == (2,)
    assert usual.skills == ("Q", "W")


def test_professional_builds_are_asked_for_once_a_day(tmp_path: Path) -> None:
    wiki = Mock(query=Mock(return_value=[row(), row(role="Coach"), row(won="No")]))
    builds = ProBuilds(wiki, tmp_path, ITEMS)
    first, second = builds.of("Gnar")
    assert (first.player, first.items, first.won, second.won) == ("Someone", (2, 1), True, False)
    assert builds.of("Gnar")[0] == first
    assert wiki.query.call_count == 1
    assert list(builds.finished_items()) == [("Staff", Role.TOP, True), ("Staff", Role.TOP, False)]


def test_the_app_plans_builds_and_ranks(
    client: TestClient, workspace: Workspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    listing = {
        str(number): {
            "name": item.name,
            "gold": {"total": item.cost, "purchasable": True},
            "maps": {"11": True},
            "from": [str(part) for part in item.parts],
            **({"into": ["2"]} if item.upgrades else {}),
        }
        for number, item in ITEMS.items()
    }
    text = json.dumps({"data": listing})
    (workspace.champions / "item.json").write_text(text, encoding="utf-8")
    fake = opgg()
    monkeypatch.setattr(Workspace, "opgg", lambda self: fake)
    wiki = Mock(query=Mock(return_value=[row()] * 20))
    monkeypatch.setattr(Workspace, "wiki", lambda self: wiki)

    assert client.get("/api/items").json()["items"]["2"]["finished"]
    question = {"champion": "Gnar", "role": "top", "against": "Jax", "enemies": ["Jax"]}
    answer = client.post("/api/builds", json=question, headers=OWN).json()
    assert answer["matchup"]["against"] == "Jax"
    assert "80% of games against Jax" in answer["changes"][0]["why"]

    bag = {"targets": [2], "owned": [], "gold": 500}
    plan = client.post("/api/purchase", json=bag, headers=OWN).json()
    assert (plan["buys"], plan["missing"]) == ([1], 2600)
    assert plan["thresholds"] == [{"gold": 400, "item": 1}, {"gold": 3000, "item": 2}]

    assert client.get("/api/builds/pro/Gnar").json()["builds"][0]["player"] == "Someone"
    (ranked,) = client.get("/api/tiers/ranked").json()["tiers"]
    assert (ranked["tier"], ranked["moved"]) == ("S", 2)
    assert client.get("/api/tiers/items").json()["tiers"][0]["names"] == ["Staff"]
    assert client.get("/api/tiers/duos").json()["tiers"] == []
    assert "no such tier list" in client.get("/api/tiers/nothing").json()["error"]
