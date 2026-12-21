import json
import time
from collections.abc import Iterator
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import pytest
from starlette.testclient import TestClient

from league_analyst.application.report import (
    REPORT_FORMAT,
    GameReport,
    Recording,
    build_report,
)
from league_analyst.domain.draft import Draft, Role, Side, TeamDraft
from league_analyst.infrastructure.champions import ChampionCatalog
from league_analyst.interface.answers import OWN_REQUEST
from league_analyst.interface.web import App
from league_analyst.interface.workspace import Workspace
from tests.application.test_report import KNOWLEDGE, recording
from tests.application.test_train import train
from tests.builders import simulated_season
from tests.domain.test_engagement import KNOWLEDGE as FIGHTS
from tests.domain.test_pro_games import game as pro_game
from tests.riot_samples import CHAMPIONS, write_replay

REPLAY = "EUW1-1234567890.rofl"
OWN = {OWN_REQUEST: "1"}


@pytest.fixture
def workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Workspace:
    monkeypatch.delenv("RIOT_API_KEY", raising=False)
    workspace = Workspace(tmp_path)
    knowledge = replace(train(simulated_season(400)), benchmarks=KNOWLEDGE.benchmarks)
    workspace.knowledge.save(knowledge)
    names = {c: {"name": c, "key": str(n)} for n, c in enumerate(CHAMPIONS)}
    names |= {f"{role}-{n}": {"name": f"{role}-{n}"} for role in Role for n in range(8)}
    workspace.champions.mkdir(parents=True)
    listing = json.dumps({"data": names})
    (workspace.champions / "champion.json").write_text(listing, encoding="utf-8")
    (tmp_path / "Replays").mkdir()
    write_replay(tmp_path / "Replays" / REPLAY)
    return workspace


@pytest.fixture
def client(workspace: Workspace) -> Iterator[TestClient]:
    app = App(workspace, (workspace.root / "Replays",)).build()
    with TestClient(app, base_url="http://localhost") as client:
        yield client


def test_the_app_loads_with_everything_it_needs(client: TestClient) -> None:
    assert "LeagueAnalyst" in client.get("/").text
    for file in ("app.js", "style.css", "fx.js", "room.html", "room.js", "logo.svg"):
        answer = client.get(f"/{file}")
        assert (answer.status_code, answer.headers["cache-control"]) == (200, "no-cache")
    state = client.get("/api/state").json()
    assert (state["hasKey"], state["replays"][0]["file"]) == (False, REPLAY)
    assert {"name": "T0", "players": {role: f"T0-{role}" for role in Role}} in state["teams"]


def finish(client: TestClient, path: str, body: dict[str, str]) -> dict[str, Any]:
    for _ in range(200):
        found = dict(client.post(path, json=body, headers=OWN).json())
        if found.get("done") or "done" not in found:
            return found
        time.sleep(0.02)
    raise AssertionError("It never finished")


def test_professional_games_can_be_searched_opened_and_compared(
    client: TestClient, workspace: Workspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert "train" in client.get("/api/pro").json()["error"]
    names = [f"{role}-{n}" for role in Role for n in (1, 2)]
    picks = {side: names[n::2] for n, side in enumerate(Side)}
    teams = [TeamDraft(side, dict(zip(Role, picks[side], strict=True))) for side in Side]
    workspace.pro_library().save([replace(pro_game(1), draft=Draft(*teams))])

    assert client.get("/api/pro?search=lck top-1").json()["games"][0]["id"] == "G1"
    assert client.get("/api/pro?search=nobody").json()["games"] == []

    drafts = {"mine": {"top": "top-2", "mid": "mid-2"}, "theirs": {"top": "top-1"}}
    (similar,) = client.post("/api/pro/similar", json=drafts, headers=OWN).json()["games"]
    assert (similar["side"], similar["won"], similar["allies"]) == (
        "red",
        False,
        ["top-2", "mid-2"],
    )

    wiki = Mock(match=Mock(return_value=None), videos=Mock(return_value={}))
    monkeypatch.setattr(Workspace, "wiki", lambda self: wiki)
    assert finish(client, "/api/pro/G1", {}) == {"game": "G1", "done": True}
    assert "no timeline" in client.get("/api/games/G1").json()["note"]
    assert "not in the library" in finish(client, "/api/pro/unknown", {})["error"]

    # A review from before fights knew items is made again when the game is opened.
    old = replace(workspace.report("G1").load(), format=1)
    workspace.report("G1").save(old)
    assert "another version" in client.get("/api/games/G1").json()["error"]
    assert finish(client, "/api/pro/G1", {}) == {"game": "G1", "done": True}
    assert workspace.report("G1").load().format == REPORT_FORMAT

    fighters = [
        {"champion": side, "side": side, "level": 9, "health": 1, "x": 0.5, "y": 0.5}
        for side in ("blue", "red")
    ]
    question: dict[str, Any] = {"side": "blue", "clock": 1200, "fighters": fighters}
    (workspace.champions / "item.json").write_text('{"data": {}}', encoding="utf-8")
    sent = client.post("/api/fight", json=question, headers=OWN)
    assert "learn-fights" in sent.json()["error"]
    workspace.fights.save(FIGHTS)
    sent = client.post("/api/fight", json=question, headers=OWN)
    assert sent.json()["engagement"]["verdict"] == "Coin flip"

    question = {"role": "top", "me": "top-1", "them": "top-2"}
    answer = finish(client, "/api/matchups", question)
    assert answer["error"] is None
    assert answer["matchup"]["numbers"]["games"] == 1
    assert answer["matchup"]["games"] == []


def test_a_draft_updates_with_every_champion(client: TestClient) -> None:
    teams = {
        side: {"name": name, "players": {}}
        for side, name in {Side.BLUE: "T0", Side.RED: "T1"}.items()
    }
    body = {"teams": teams, "firstPick": "blue", "champions": ["mid-1", "mid-2"]}
    view = client.post("/api/draft", json=body, headers=OWN).json()
    assert len(view["steps"]) == 3
    assert (view["next_action"], view["next_side"]) == ("ban", "blue")
    body["champions"] = ["mid-1", "mid-1"]
    answer = client.post("/api/draft", json=body, headers=OWN)
    assert (answer.status_code, "only be banned" in answer.json()["error"]) == (400, True)


def test_a_replay_can_be_reviewed_and_opened(client: TestClient) -> None:
    assert client.get("/api/games/EUW1-1234567890").status_code == 404
    answer = client.post(f"/api/games/{REPLAY}", headers=OWN).json()
    assert answer == {"game": "EUW1-1234567890", "done": True}
    game = client.get("/api/games/EUW1-1234567890").json()
    assert "Riot API key" in game["note"]
    assert game["players"][0]["comparisons"][0]["stat"] == "cs"


def test_a_review_from_another_version_is_explained(
    client: TestClient, workspace: Workspace
) -> None:
    workspace.report_file("old").parent.mkdir(exist_ok=True)
    workspace.report_file("old").write_text('{"video": "old.mp4"}', encoding="utf-8")
    answer = client.get("/api/games/old")
    assert (answer.status_code, "Review it again" in answer.json()["error"]) == (409, True)


def test_uploads_are_checked_and_stay_in_their_folder(
    client: TestClient, workspace: Workspace, tmp_path: Path
) -> None:
    content = write_replay(tmp_path / "mine.rofl").read_bytes()
    name = "..%5C..%5Cescape.rofl"
    answer = client.put(f"/api/uploads/{name}", content=content, headers=OWN)
    saved = workspace.uploads / answer.json()["file"]
    assert saved.read_bytes() == content
    assert client.post(f"/api/games/{saved.name}", headers=OWN).json()["done"]
    assert client.put("/api/uploads/virus.exe", content=b"x", headers=OWN).status_code == 400


def test_other_websites_cannot_use_the_app(client: TestClient) -> None:
    assert client.post(f"/api/games/{REPLAY}").status_code == 403
    assert client.get("/api/state", headers={"host": "evil.example"}).status_code == 400


def test_videos_come_in_pieces_and_only_from_reviews(
    client: TestClient, workspace: Workspace, tmp_path: Path
) -> None:
    (tmp_path / "final.mp4").write_bytes(b"0123456789")
    base = recording(with_timeline=True)
    parts = Recording(base.draft, base.timeline, video=str(tmp_path / "final.mp4"))
    report: GameReport = build_report(parts, KNOWLEDGE)
    workspace.report("final").save(report)
    answer = client.get("/video/final", headers={"range": "bytes=2-4"})
    assert (answer.status_code, answer.content) == (206, b"234")
    assert client.get("/video/riot-key.txt").status_code == 404


def test_a_catalog_is_needed(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="fetch-vision"):
        Workspace(tmp_path).catalog()
    assert ChampionCatalog({"MonkeyKing": "Wukong"}, tmp_path).display_name("monkeyking")
