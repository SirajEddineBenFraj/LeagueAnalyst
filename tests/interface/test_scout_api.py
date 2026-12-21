import time
from dataclasses import replace
from typing import Any
from unittest.mock import Mock

import pytest
from starlette.testclient import TestClient

from league_analyst.domain.draft import Role
from league_analyst.domain.scouting import Pick, PlayerScout
from league_analyst.interface.workspace import Workspace
from tests.application.test_study_matchup import Source
from tests.domain.test_scouting import played
from tests.interface.test_web import OWN, client, workspace

__all__ = ["client", "workspace"]


@pytest.fixture
def scouted(client: TestClient, workspace: Workspace) -> TestClient:
    workspace.pro_library().save([played(n, won=n % 3 == 0) for n in range(30)])
    return client


def test_an_opponent_can_be_scouted(scouted: TestClient) -> None:
    answer = scouted.get("/api/scout/Us").json()
    assert answer["scout"]["record"] == {"games": 30, "won": 10}
    assert answer["latest"][0]["id"] == "G29"
    assert "no games" in scouted.get("/api/scout/Nobody").json()["error"]


def test_warns_about_champions_they_beat(scouted: TestClient) -> None:
    pools = {"pools": {"top": ["T-top", "Gnar"]}}
    beaten = scouted.post("/api/scout/Them/risks", json={"pools": {"top": ["Gnar"]}}, headers=OWN)
    (risk,) = beaten.json()["risks"]
    assert (risk["mine"], risk["theirs"], risk["record"]["won"]) == ("Gnar", "T-top", 10)
    assert scouted.post("/api/scout/Us/risks", json=pools, headers=OWN).json()["risks"] == []


def test_the_jungler_is_watched_in_the_background(
    scouted: TestClient, workspace: Workspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    games = [replace(played(n), game_id=f"LOLTMNT_{n}") for n in range(12)]
    workspace.pro_library().save(games)
    source = Source()
    monkeypatch.setattr(Workspace, "lanes", lambda self: source)
    answer: dict[str, Any] = {}
    for _ in range(200):
        answer = scouted.post("/api/scout/Us/jungler", json={}, headers=OWN).json()
        if answer["done"]:
            break
        time.sleep(0.02)
    assert answer["error"] is None
    assert len(answer["jungler"]["games"]) == 8
    assert answer["jungler"]["clears"]["games"] == 8
    assert answer["jungler"]["games"][0]["lane"]["role"] == Role.JUNGLE


def test_preps_squads_and_plays_are_saved(client: TestClient) -> None:
    prep = {"opponent": "Them", "day": "2026-12-28", "best_of": 3, "done": ["scout"]}
    assert client.put("/api/preps/them", json=prep, headers=OWN).json()["saved"]["day"]
    squad = {"name": "Us", "players": {"top": "Me"}, "pools": {"top": ["Gnar", "Jax"]}}
    client.put("/api/squads/mine", json=squad, headers=OWN)
    assert client.get("/api/squads").json()["squads"]["mine"]["pools"]["top"] == ["Gnar", "Jax"]
    mark = {"kind": "arrow", "x": 0.2, "y": 0.3, "to": [0.5, 0.5]}
    play = {"name": "Dragon", "slides": [{"title": "Setup", "marks": [mark]}]}
    saved = client.put("/api/plays/dragon", json=play, headers=OWN).json()["saved"]
    assert saved["slides"][0]["marks"][0]["to"] == [0.5, 0.5]
    wrong = {**prep, "best_of": 4}
    assert "best of" in client.put("/api/preps/them", json=wrong, headers=OWN).json()["error"]


def test_only_my_own_replays_open_in_league(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    player = Mock()
    monkeypatch.setattr("league_analyst.interface.web.ReplayPlayer", lambda: player)
    monkeypatch.setattr("league_analyst.interface.web.installed_patch", lambda: "16.19")
    asked = {"second": 120, "player": "Me"}
    sent = client.post("/api/league/EUW1-1234567890", json=asked, headers=OWN).json()
    for _ in range(100):
        if client.get(f"/api/jobs/{sent['job']}").json()["done"]:
            break
        time.sleep(0.01)
    path, second, name = player.watch.call_args.args
    assert (path.name, second, name) == ("EUW1-1234567890.rofl", 120, "Me")
    refused = client.post("/api/league/..%5Csecret", json=asked, headers=OWN).json()
    assert "not in your replay folder" in refused["error"]


def test_a_replay_of_another_patch_is_refused_at_once(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    player = Mock()
    monkeypatch.setattr("league_analyst.interface.web.ReplayPlayer", lambda: player)
    monkeypatch.setattr("league_analyst.interface.web.installed_patch", lambda: "16.24")
    refused = client.post("/api/league/EUW1-1234567890", json={}, headers=OWN).json()
    assert "from patch 16.19, and League only plays 16.24" in refused["error"]
    player.watch.assert_not_called()
    state = client.get("/api/state").json()
    assert (state["leaguePatch"], state["replays"][0]["patch"]) == ("16.24", "16.19")


def test_a_team_without_pro_games_is_scouted_by_riot_id(
    scouted: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    ranked = Mock()
    pool = (Pick("T-top", 50, 30),)
    ranked.scout.side_effect = lambda name, region, role: (
        PlayerScout(name, role, 200, pool, None) if name != "Gone#1" else None
    )
    monkeypatch.setattr(Workspace, "ranked_players", lambda self: ranked)
    body = {"region": "EUW", "players": {"top": "Them#1", "mid": "Gone#1", "bot": ""}}
    answer = scouted.post(
        "/api/scout/players", json=body | {"pools": {"top": ["Gnar"]}}, headers=OWN
    ).json()
    assert [player["name"] for player in answer["players"]] == ["Them#1"]
    assert (answer["missing"], answer["targets"][0]["champion"]) == (["Gone#1"], "T-top")
    assert answer["risks"][0]["mine"] == "Gnar"
    wrong = scouted.post(
        "/api/scout/players", json=body | {"players": {"top": "NoTag"}, "pools": {}}, headers=OWN
    )
    assert "has a # in it" in wrong.json()["error"]
