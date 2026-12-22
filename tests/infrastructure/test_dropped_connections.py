"""Services hang up in the middle of an answer. People get told so, in words they understand."""

from collections.abc import Callable, Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread

import pytest

from league_analyst.domain.draft import Role
from league_analyst.infrastructure.downloads import DownloadError, download
from league_analyst.infrastructure.league_client import LeagueClientError, ReplayPlayer
from league_analyst.infrastructure.leaguepedia import Leaguepedia, LeaguepediaError
from league_analyst.infrastructure.opgg import OpGg, OpGgError
from league_analyst.infrastructure.riot_api import RiotApiError, RiotMatches
from league_analyst.infrastructure.youtube import Subject, YouTube, YouTubeError

type Ask = Callable[[str, Path], object]


class HangsUp(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.rfile.read(int(self.headers["Content-Length"] or 0))
        if "half" in self.path:
            self.send_response(200)
            self.send_header("Content-Length", "99")
            self.end_headers()
            self.wfile.write(b"{")

    def do_POST(self) -> None:
        self.do_GET()

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def server() -> Iterator[str]:
    with HTTPServer(("127.0.0.1", 0), HangsUp) as http:
        Thread(target=http.serve_forever, args=(0.01,), daemon=True).start()
        yield f"http://127.0.0.1:{http.server_port}"
        http.shutdown()


@pytest.mark.parametrize("way", ["at once", "half"])
@pytest.mark.parametrize(
    ("ask", "problem"),
    [
        (lambda url, folder: download(url, folder / "2026.csv"), DownloadError),
        (lambda url, folder: OpGg(folder, url).best_players("Gnar"), OpGgError),
        (lambda url, folder: RiotMatches("key", folder, url).fetch("EUW1_1"), RiotApiError),
        (lambda url, folder: Leaguepedia(folder, url, 0.001).match("a_1"), LeaguepediaError),
        (
            lambda url, folder: YouTube("key", folder, url, url).find(Subject(Role.TOP, "Gnar")),
            YouTubeError,
        ),
        (
            lambda url, folder: ReplayPlayer(url, lambda file: None, 0.001).watch(folder, 0, None),
            LeagueClientError,
        ),
    ],
    ids=["download", "opgg", "riot", "leaguepedia", "youtube", "league"],
)
def test_a_dropped_connection_is_explained(
    server: str, tmp_path: Path, ask: Ask, problem: type[Exception], way: str
) -> None:
    with pytest.raises(problem):
        ask(f"{server}/{way.replace(' ', '-')}", tmp_path)
