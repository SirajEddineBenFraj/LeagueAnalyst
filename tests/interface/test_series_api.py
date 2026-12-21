from typing import Any
from unittest.mock import Mock

import pytest
from starlette.testclient import TestClient

from league_analyst.infrastructure.youtube import YouTube
from league_analyst.interface import series_api
from league_analyst.interface.series_api import InvitesApi, RoomsApi
from league_analyst.interface.workspace import Workspace
from tests.interface.test_web import OWN, client, workspace

__all__ = ["client", "workspace"]

SERIES = {"name": "Finals", "teams": [{"name": "Us"}, {"name": "Them"}], "best_of": 5}


def test_plans_are_saved_listed_and_removed(client: TestClient, workspace: Workspace) -> None:
    plan = {**SERIES, "games": [{"champions": ["Gnar", "Vi"], "note": "Ban their comfort"}]}
    saved = client.put("/api/plans/finals-b", json=plan, headers=OWN).json()["saved"]
    assert saved["used"] == [[], []]
    (workspace.root / "data" / "plans" / "broken.json").write_text("{", encoding="utf-8")
    plans = client.get("/api/plans").json()["plans"]
    assert plans["finals-b"]["games"][0]["note"] == "Ban their comfort"
    assert "broken" not in plans

    twice = {**SERIES, "games": [{"champions": ["Gnar", "Gnar"]}]}
    answer = client.put("/api/plans/twice", json=twice, headers=OWN).json()
    assert answer["error"] == "Game 1 repeats a champion that is gone"
    outside = client.put("/api/plans/..%5Cknowledge", json=plan, headers=OWN)
    assert outside.status_code == 400

    client.delete("/api/plans/finals-b", headers=OWN)
    assert client.get("/api/plans").json()["plans"] == {}


def test_tier_lists_are_checked_before_they_are_saved(client: TestClient) -> None:
    rows = [{"name": "S", "entries": [["Jinx", "Lulu"]]}, {"name": "A"}]
    duos = {"name": "Lanes", "kind": "duos", "rows": rows}
    assert client.put("/api/tierlists/lanes", json=duos, headers=OWN).json()["saved"]["rows"]
    alone = {**duos, "rows": [{"name": "S", "entries": [["Jinx"]]}]}
    assert (
        "two champions" in client.put("/api/tierlists/x", json=alone, headers=OWN).json()["error"]
    )
    twice = {**duos, "rows": [{"name": "S", "entries": [["Jinx", "Lulu"], ["Lulu", "Jinx"]]}]}
    assert "one tier" in client.put("/api/tierlists/x", json=twice, headers=OWN).json()["error"]
    assert list(client.get("/api/tierlists").json()["tierlists"]) == ["lanes"]


def act(client: TestClient, room: str, action: str, key: str = "", **body: Any) -> dict[str, Any]:
    headers = {**OWN, "x-seat": key}
    return dict(client.post(f"/rooms/{room}/{action}", json=body, headers=headers).json())


def test_two_people_draft_against_each_other(client: TestClient) -> None:
    opened = client.post("/api/rooms", json={"series": SERIES, "seconds": 1}, headers=OWN).json()
    room, (us, them) = opened["room"], opened["keys"]
    assert act(client, room, "join", us)["seat"] == 0
    assert act(client, room, "join", them)["joined"] == [0, 1]
    assert act(client, room, "hover", us, champion="Gnar")["hovered"] == "Gnar"
    assert "not your turn" in act(client, room, "lock", them, champion="Vi")["error"]
    assert "Only the two teams" in act(client, room, "lock", champion="Vi")["error"]
    assert "no champion" in act(client, room, "lock", us, champion="<script>")["error"]
    state = act(client, room, "lock", us, champion="Gnar")
    assert state["turn"] == {"action": "ban", "side": "red", "seat": 1}
    assert state["secondsPerTurn"] == 15

    watching = client.get(f"/rooms/{room}?after={state['version'] - 1}").json()
    assert (watching["seat"], watching["series"]["games"][0]["champions"]) == (None, ["Gnar"])
    assert us not in str(watching)
    assert them not in str(watching)
    assert "closed" in client.get("/rooms/unknown").json()["error"]


def test_guests_reach_rooms_and_nothing_else(workspace: Workspace) -> None:
    rooms = RoomsApi(lambda: {"Gnar": "Gnar"})
    with TestClient(InvitesApi(workspace, rooms).public_app()) as guest:
        assert len(guest.get("/champions").json()["champions"]) > 0
        for private in ("/api/state", "/api/plans", "/api/games/demo", "/video/demo", "/api/rooms"):
            assert guest.get(private).status_code == 404


def test_the_internet_option_explains_what_is_missing(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(series_api.shutil, "which", Mock(return_value=None))
    answer = client.post("/api/rooms/share", json={"to": "internet"}, headers=OWN).json()
    assert "winget install" in answer["error"]


def test_player_videos_can_be_pinned_to_a_matchup(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("YOUTUBE_API_KEY", raising=False)
    about = {"title": "A lane", "author_name": "Someone"}
    monkeypatch.setattr(YouTube, "_get", Mock(return_value=about))
    lane = {"role": "top", "me": "Gnar", "them": "Jax"}
    link = {**lane, "link": "https://youtu.be/c5ZgeZ0QdDI", "start": 12}
    assert client.post("/api/videos/pin", json=link, headers=OWN).json()["video"]["title"]
    found = client.post("/api/videos", json=lane, headers=OWN).json()
    assert (found["hasKey"], found["pinned"][0]["start_second"]) == (False, 12)
    client.post("/api/videos/unpin", json={**lane, "video": "c5ZgeZ0QdDI"}, headers=OWN)
    assert client.post("/api/videos", json=lane, headers=OWN).json()["pinned"] == []
