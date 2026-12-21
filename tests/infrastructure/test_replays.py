import json
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread

import pytest

from league_analyst.domain.draft import Role, Side
from league_analyst.domain.events import EventKind
from league_analyst.domain.players import Stat
from league_analyst.infrastructure.champions import ChampionCatalog
from league_analyst.infrastructure.replay_reader import RoflReader
from league_analyst.infrastructure.riot_api import RiotApiError, RiotMatches, load_key
from league_analyst.infrastructure.riot_timeline import read_timeline
from league_analyst.infrastructure.rofl import ReplayError, read_replay
from tests.riot_samples import CHAMPIONS, MATCH_ID, riot_match, riot_timeline, write_replay

NAME = "EUW1-1234567890.rofl"
CATALOG = ChampionCatalog(
    {c: "Wukong" if c == "MonkeyKing" else c for c in CHAMPIONS}, Path(), {266: "Aatrox"}
)
requests: list[str] = []


class Riot(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        requests.append(self.path)
        if self.headers["X-Riot-Token"] != "good-key":
            self.send_error(403)
            return
        self.send_response(200)
        self.end_headers()
        answer = riot_timeline() if self.path.endswith("/timeline") else riot_match()
        self.wfile.write(json.dumps(answer).encode())

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def riot() -> Iterator[str]:
    requests.clear()
    with HTTPServer(("127.0.0.1", 0), Riot) as http:
        Thread(target=http.serve_forever, args=(0.01,), daemon=True).start()
        yield f"http://127.0.0.1:{http.server_port}"
        http.shutdown()


@pytest.mark.parametrize("old_format", [True, False])
def test_reads_both_replay_formats(tmp_path: Path, old_format: bool) -> None:
    replay = read_replay(write_replay(tmp_path / NAME, old_format=old_format))
    assert (replay.match_id, replay.seconds) == (MATCH_ID, 1200)
    assert len(replay.players) == 10
    player = replay.players[1]
    assert (player.side, player.role, player.champion) == (Side.BLUE, Role.JUNGLE, "Vi")
    assert player.won
    assert player.per_minute[Stat.CS] == 6


@pytest.mark.parametrize(
    ("content", "message"),
    [(b"PNG", "not a League of Legends replay"), (b"RIOT\x02\x00broken!!", "may be damaged")],
)
def test_explains_files_it_cannot_read(tmp_path: Path, content: bytes, message: str) -> None:
    (tmp_path / NAME).write_bytes(content)
    with pytest.raises(ReplayError, match=message):
        read_replay(tmp_path / NAME)


def test_other_game_modes_are_refused(tmp_path: Path) -> None:
    with pytest.raises(ReplayError, match="Summoner's Rift"):
        read_replay(write_replay(tmp_path / NAME, TEAM_POSITION="", INDIVIDUAL_POSITION="Invalid"))


def test_the_timeline_has_who_where_and_when() -> None:
    timeline, events = read_timeline(riot_match(), riot_timeline(), CATALOG.display_name)
    kill, baron, tower = events
    assert (kill.killer, kill.victim, kill.assists, kill.gold) == ("Vi", "Wukong", ("Gnar",), 800)
    assert (kill.side, baron.kind, tower.side) == (Side.BLUE, EventKind.BARON, Side.RED)
    assert (kill.x, kill.y) == (pytest.approx(0.5, abs=1e-3), pytest.approx(0.5, abs=1e-3))
    # Kill gold lands at the kill, not spread over the minute.
    assert kill.after.gold_lead - kill.before.gold_lead == pytest.approx(800, abs=5)
    assert timeline[-1].blue.barons == 1
    assert timeline[-1].gold_lead == 800


def test_the_dead_leave_the_map_until_they_respawn() -> None:
    timeline, _ = read_timeline(riot_match(), riot_timeline(), CATALOG.display_name)

    def on_map(clock: int) -> bool:
        snapshot = next(s for s in timeline if s.clock >= clock)
        return "Wukong" in {position.champion for position in snapshot.positions}

    assert (on_map(615), on_map(625), on_map(660)) == (True, False, True)


def test_each_match_is_asked_for_once(riot: str, tmp_path: Path) -> None:
    matches = RiotMatches("good-key", tmp_path / "matches", riot)
    assert matches.fetch(MATCH_ID) == matches.fetch(MATCH_ID)
    assert len(requests) == 2


def test_explains_a_bad_key_without_showing_it(riot: str, tmp_path: Path) -> None:
    with pytest.raises(RiotApiError, match="expired or is wrong") as problem:
        RiotMatches("secret-key", tmp_path, riot).fetch(MATCH_ID)
    assert "secret-key" not in str(problem.value)
    with pytest.raises(RiotApiError, match="not a public server"):
        RiotMatches("good-key", tmp_path, riot).fetch("TRLH1_1234567890")


def test_the_key_can_come_from_a_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("RIOT_API_KEY", raising=False)
    assert load_key(tmp_path / "key.txt") is None
    (tmp_path / "key.txt").write_text(" my-key \n", encoding="utf-8-sig")
    assert load_key(tmp_path / "key.txt") == "my-key"


def test_a_replay_with_a_key_has_everything(riot: str, tmp_path: Path) -> None:
    replay = write_replay(tmp_path / NAME)
    recording = RoflReader(RiotMatches("good-key", tmp_path, riot), CATALOG).read(replay)
    assert recording.note is None
    assert recording.draft.red.picks[Role.MID] == "Wukong"
    assert recording.bans[Side.BLUE] == ("Aatrox",)
    assert recording.timeline


@pytest.mark.parametrize(
    ("name", "key", "note"),
    [
        (NAME, None, "Add a Riot API key"),
        (NAME, "bad", "expired or is wrong"),
        ("final.rofl", "good-key", "lost its match ID"),
    ],
)
def test_a_replay_alone_still_has_the_draft(
    riot: str, tmp_path: Path, name: str, key: str | None, note: str
) -> None:
    reader = RoflReader(RiotMatches(key, tmp_path / "matches", riot), CATALOG)
    recording = reader.read(write_replay(tmp_path / name))
    assert note in str(recording.note)
    assert recording.timeline == ()
    assert len(recording.results) == 10
