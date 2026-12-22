import json
import os
import threading
import time
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest

from league_analyst.domain.draft import Role, Side
from league_analyst.infrastructure.champions import ChampionCatalog
from league_analyst.infrastructure.opgg import (
    KEEP_SECONDS,
    OpGg,
    OpGgError,
    code_name,
    read_answer,
)
from league_analyst.infrastructure.ranked_games import ChallengerGames
from league_analyst.infrastructure.riot_api import RiotMatches
from tests.riot_samples import CHAMPIONS, POSITIONS

LEADERBOARD = """class Board: leaderboard
class Entry: rank,summoner
class Summoner: game_name,tagline

Board([Entry(1,Summoner("Best Gnar","KR1")),Entry(-2,Summoner("Second","1234"))])"""


class Services(BaseHTTPRequestHandler):
    """OP.GG and Riot in one. Riot is busy on the first question."""

    asked: list[str]
    broken: bool

    def do_POST(self) -> None:
        # Hanging up on a question nobody read breaks the connection on Windows.
        self.rfile.read(int(self.headers["Content-Length"]))
        self.server.asked.append("opgg")  # type: ignore[attr-defined]
        failed = self.server.broken  # type: ignore[attr-defined]
        result = {"isError": True} if failed else {"content": [{"text": LEADERBOARD}]}
        text = json.dumps({"result": result})
        self._send(200, f"event: message\ndata: {text}\n\n".encode())

    def do_GET(self) -> None:
        asked: list[str] = self.server.asked  # type: ignore[attr-defined]
        asked.append(self.path)
        if len([path for path in asked if path != "opgg"]) == 1:
            self._send(429, b"{}")
        elif "by-riot-id" in self.path:
            self._send(200, b'{"puuid": "secret"}')
        elif "/ids" in self.path:
            self._send(200, b'["KR_1", "KR_2"]' if "secret" in self.path else b"[]")
        else:
            self._send(200, json.dumps(ranked_match(self.path)).encode())

    def _send(self, status: int, content: bytes) -> None:
        self.send_response(status)
        self.send_header("Retry-After", "0")
        self.end_headers()
        self.wfile.write(content)

    def log_message(self, format: str, *args: object) -> None:
        pass


def ranked_match(path: str) -> dict[str, Any]:
    """Only KR_1 has roles for everyone."""
    players = [
        {
            "championName": champion,
            "teamId": 100 if number < 5 else 200,
            "teamPosition": POSITIONS[number % 5] if path.endswith("KR_1") else "",
            "riotIdGameName": f"Player {number}",
        }
        for number, champion in enumerate(CHAMPIONS)
    ]
    info = {
        "participants": players,
        "teams": [{"teamId": 100, "win": False}, {"teamId": 200, "win": True}],
        "gameCreation": 1_790_000_000_000,
        "gameVersion": "16.24.1.1",
        "gameDuration": 1500,
    }
    return {"info": info}


@pytest.fixture
def services() -> Iterator[HTTPServer]:
    with HTTPServer(("127.0.0.1", 0), Services) as http:
        http.asked = []  # type: ignore[attr-defined]
        http.broken = False  # type: ignore[attr-defined]
        threading.Thread(target=http.serve_forever, args=(0.01,), daemon=True).start()
        yield http
        http.shutdown()


def address(server: HTTPServer) -> str:
    return f"http://127.0.0.1:{server.server_port}"


def test_reads_both_kinds_of_answer() -> None:
    assert read_answer('{"data": 1}') == {"data": 1}
    first = {"rank": 1, "summoner": {"game_name": "Best Gnar", "tagline": "KR1"}}
    assert read_answer(LEADERBOARD)["leaderboard"][0] == first
    assert read_answer(LEADERBOARD)["leaderboard"][1]["rank"] == -2


def test_an_answer_is_never_run_as_code() -> None:
    with pytest.raises((ValueError, KeyError)):
        read_answer("class A: b\n\n__import__('os').getcwd()")


@pytest.mark.parametrize(
    ("name", "code"),
    [("Kai'Sa", "KAISA"), ("Nunu & Willump", "NUNU_WILLUMP"), ("Dr. Mundo", "DR_MUNDO")],
)
def test_writes_names_the_way_opgg_does(name: str, code: str) -> None:
    assert code_name(name) == code


def test_keeps_answers_for_a_day_and_old_ones_for_emergencies(
    services: HTTPServer, tmp_path: Path
) -> None:
    opgg = OpGg(tmp_path, address(services))
    assert opgg.best_players("Gnar") == opgg.best_players("Gnar")
    assert services.asked == ["opgg"]  # type: ignore[attr-defined]
    (kept,) = tmp_path.iterdir()
    long_ago = time.time() - KEEP_SECONDS - 60
    os.utime(kept, (long_ago, long_ago))
    services.broken = True  # type: ignore[attr-defined]
    assert opgg.best_players("Gnar")[0] == ("Best Gnar", "KR1")
    with pytest.raises(OpGgError, match="didn't answer"):
        opgg.best_players("Jax")


def test_finds_a_matchup_in_the_games_of_the_best_players(
    services: HTTPServer, tmp_path: Path
) -> None:
    catalog = ChampionCatalog({c: c for c in CHAMPIONS}, Path())
    opgg = OpGg(tmp_path / "opgg", address(services))
    riot = RiotMatches("key", tmp_path / "matches", address(services))
    found = list(ChallengerGames(opgg, riot, catalog).find(Role.TOP, "Gnar", "Jax"))
    assert {game.game_id for game in found} == {"KR_1"}
    assert found[0].winner is Side.RED
    assert found[0].draft.blue.players[Role.TOP] == "Player 0"
    assert any("Best%20Gnar/KR1" in path for path in services.asked)  # type: ignore[attr-defined]
    without_key = ChallengerGames(opgg, RiotMatches(None, tmp_path / "none"), catalog)
    assert list(without_key.find(Role.TOP, "Gnar", "Jax")) == []
