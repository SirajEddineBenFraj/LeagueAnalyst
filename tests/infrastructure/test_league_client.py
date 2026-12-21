import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest

from league_analyst.infrastructure.league_client import (
    LeagueClientError,
    ReplayPlayer,
    installed_patch,
)

asked: list[tuple[str, dict[str, Any]]] = []
is_open = threading.Event()


class League(BaseHTTPRequestHandler):
    """Answers only once a replay is open, like the real one."""

    def do_GET(self) -> None:
        self._answer({"length": 1800, "time": 0})

    def do_POST(self) -> None:
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        asked.append((self.path, body))
        self._answer(body)

    def _answer(self, content: dict[str, Any]) -> None:
        self.send_response(200 if is_open.is_set() else 404)
        self.end_headers()
        self.wfile.write(json.dumps(content).encode())

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def league() -> Iterator[str]:
    asked.clear()
    is_open.clear()
    with HTTPServer(("127.0.0.1", 0), League) as http:
        threading.Thread(target=http.serve_forever, args=(0.01,), daemon=True).start()
        yield f"http://127.0.0.1:{http.server_port}/replay"
        http.shutdown()


def test_opens_a_replay_and_follows_one_player(league: str) -> None:
    opened: list[Path] = []

    def open_file(path: Path) -> None:
        opened.append(path)
        is_open.set()

    player = ReplayPlayer(league, open_file, patience=0.001)
    player.watch(Path("game.rofl"), 180, "Me")
    player.watch(Path("game.rofl"), 300, None)
    assert opened == [Path("game.rofl")]
    assert asked == [
        ("/replay/playback", {"time": 180, "paused": False}),
        ("/replay/render", {"cameraAttached": True, "selectionName": "Me"}),
        ("/replay/playback", {"time": 300, "paused": False}),
    ]


def test_explains_a_replay_that_does_not_open(league: str) -> None:
    player = ReplayPlayer(league, lambda path: None, patience=0)
    with pytest.raises(LeagueClientError, match="EnableReplayApi=1"):
        player.watch(Path("old.rofl"), 0, None)


def test_knows_which_patch_is_installed(tmp_path: Path) -> None:
    game = tmp_path / "League of Legends" / "Game"
    game.mkdir(parents=True)
    settings = tmp_path / "settings.yaml"
    assert installed_patch(settings) is None
    folder = str(game.parent).replace("\\", "\\\\")
    settings.write_text(f'locale: "en"\nproduct_install_full_path: "{folder}"\n', "utf-8")
    assert installed_patch(settings) is None
    version = {"version": "16.24.8469498+branch.releases-16-24"}
    (game / "code-metadata.json").write_text(json.dumps(version), "utf-8")
    assert installed_patch(settings) == "16.24"


def test_a_refusal_by_windows_says_what_to_do(monkeypatch: pytest.MonkeyPatch) -> None:
    def refuse(path: Path) -> None:
        raise PermissionError(5, "Access is denied")

    monkeypatch.setattr("os.startfile", refuse, raising=False)
    with pytest.raises(LeagueClientError, match="Start League from the Riot Client"):
        ReplayPlayer("http://127.0.0.1:1/replay", patience=0).watch(Path("a.rofl"), 0, None)
