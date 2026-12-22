import json
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread
from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest

from league_analyst.domain.draft import Draft, Side, TeamDraft
from league_analyst.domain.pro_games import ProGame
from league_analyst.infrastructure.champions import ChampionCatalog
from league_analyst.infrastructure.leaguepedia import Leaguepedia, LeaguepediaError
from league_analyst.infrastructure.oracles_elixir import OraclesElixirHistory
from league_analyst.infrastructure.pro_library import ProLibrary
from league_analyst.infrastructure.pro_reader import LeaguepediaReader
from league_analyst.infrastructure.riot_timeline import read_pauses
from tests.builders import simulated_season, write_oracles_elixir
from tests.domain.test_pro_games import game
from tests.riot_samples import CHAMPIONS, riot_match, riot_timeline

LINK = "https://youtu.be/c5ZgeZ0QdDI?t="
CATALOG = ChampionCatalog({c: c for c in CHAMPIONS}, Path())
questions: list[dict[str, list[str]]] = []
busy = 0


class Wiki(BaseHTTPRequestHandler):
    """Knows one game, G1. Its video links are in the second table only for G2."""

    def do_GET(self) -> None:
        global busy
        question = parse_qs(urlparse(self.path).query)
        questions.append(question)
        answer: dict[str, Any]
        if busy:
            busy -= 1
            answer = {"error": {"code": "ratelimited", "info": "slow down"}}
        elif question["action"] == ["query"]:
            answer = {"query": {"pages": [self.page(t) for t in question["titles"][0].split("|")]}}
        else:
            answer = {"cargoquery": [{"title": row} for row in self.rows(question)]}
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps(answer).encode())

    @staticmethod
    def page(title: str) -> dict[str, Any]:
        if ":G1" not in title:
            return {"title": title, "missing": True}
        player = {
            "kills": 1, "deaths": 1, "assists": 1, "goldEarned": 12000, "visionScore": 20,
            "totalMinionsKilled": 200, "neutralMinionsKilled": 0, "totalDamageDealtToChampions": 1,
        }  # fmt: skip
        info = riot_match()["info"]
        info["gameDuration"] = 1200
        info["participants"] = [person | player for person in info["participants"]]
        content = riot_timeline()["info"] if title.endswith("/Timeline") else info
        text = json.dumps(content)
        return {"title": title, "revisions": [{"slots": {"main": {"content": text}}}]}

    @staticmethod
    def rows(question: dict[str, list[str]]) -> list[dict[str, str]]:
        where = question["where"][0]
        if question["tables"] == ["MatchScheduleGame"] and '"G1"' in where:
            return [{"game": "G1", "VodPB": f"{LINK}100", "VodGameStart": f"{LINK}600", "Vod": ""}]
        if question["tables"] == ["ScoreboardGames"] and '"G2"' in where:
            return [{"game": "G2", "Vod": f"{LINK}50"}]
        return []

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def wiki(tmp_path: Path) -> Iterator[Leaguepedia]:
    questions.clear()
    with HTTPServer(("127.0.0.1", 0), Wiki) as http:
        Thread(target=http.serve_forever, args=(0.01,), daemon=True).start()
        address = f"http://127.0.0.1:{http.server_port}/api.php"
        yield Leaguepedia(tmp_path / "pro", address, patience=0.001)
        http.shutdown()


def sample(number: int) -> ProGame:
    names = [CATALOG.names[key] for key in CHAMPIONS]
    roles = list(game().draft.blue.picks)
    teams = (names[:5], names[5:])
    sides = [TeamDraft(f"T{n}", dict(zip(roles, t, strict=True))) for n, t in enumerate(teams)]
    return game(number, Draft(*sides))


def test_reviews_a_game_with_its_broadcast(wiki: Leaguepedia) -> None:
    recording = LeaguepediaReader(wiki, CATALOG).read(sample(1))
    assert recording.note is None
    assert recording.vod is not None
    assert recording.timeline[0].video_second == 581
    assert recording.timeline[-1].video_second == 581 + 1200
    assert [player.role for player in recording.results[:5]] == list(game().draft.blue.picks)
    asked = len(questions)
    LeaguepediaReader(wiki, CATALOG).read(sample(1))
    assert len(questions) == asked


def test_a_game_without_riot_data_still_has_its_video(wiki: Leaguepedia) -> None:
    recording = LeaguepediaReader(wiki, CATALOG).read(sample(2))
    assert recording.timeline == ()
    assert "no timeline" in str(recording.note)
    assert recording.vod is not None
    assert not recording.vod.exact


def test_asks_for_many_videos_at_once(wiki: Leaguepedia) -> None:
    assert set(wiki.videos("G1", "G2", "G3")) == {"G1", "G2"}
    assert len(questions) == 2


def test_waits_when_the_wiki_is_busy_and_gives_up_in_the_end(wiki: Leaguepedia) -> None:
    global busy
    busy = 2
    assert wiki.videos("G1")
    busy = 99
    with pytest.raises(LeaguepediaError, match="busy"):
        wiki.videos("G2")
    busy = 0


def test_names_cannot_change_the_question(wiki: Leaguepedia) -> None:
    wiki.videos('G1" OR "1"="1')
    assert questions[0]["where"] == ['RiotPlatformGameId IN ("G1 OR 11")']


def test_the_library_keeps_every_game(tmp_path: Path) -> None:
    write_oracles_elixir(tmp_path / "2026.csv", simulated_season(12))
    library = ProLibrary(tmp_path / "pro.sqlite")
    assert library.games() == []
    saved = library.save(OraclesElixirHistory([tmp_path / "2026.csv"]).pro_games())
    assert saved == len(library.games()) == 12
    found = library.find("G3")
    assert found is not None
    assert found.kills[Side.BLUE] == 12
    assert len(set(found.bans[Side.RED])) == 5
    assert library.find("missing") is None

    # Another part of the app updates the same file.
    ProLibrary(tmp_path / "pro.sqlite").save(library.games()[:5])
    assert len(library.games()) == 5


def test_measures_pauses_in_real_time() -> None:
    timeline = riot_timeline()
    started = {"type": "PAUSE_END", "timestamp": 0, "realTimestamp": 1_000_000}
    resumed = {"type": "PAUSE_END", "timestamp": 300_000, "realTimestamp": 1_420_000}
    timeline["info"]["frames"][0]["events"].append(started)
    timeline["info"]["frames"][5]["events"].append(resumed)
    (pause,) = read_pauses(timeline)
    assert (pause.clock, pause.seconds) == (300, 120)
