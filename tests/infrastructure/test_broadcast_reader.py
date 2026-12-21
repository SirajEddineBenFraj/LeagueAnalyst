from pathlib import Path

import pytest

from league_analyst.application.ports import VodScan
from league_analyst.domain.draft import Role, Side
from league_analyst.domain.timeline import build_timeline
from league_analyst.infrastructure.broadcast_reader import BroadcastReader
from league_analyst.infrastructure.layout import Frame
from league_analyst.infrastructure.portraits import DraftNotRecognisedError
from league_analyst.infrastructure.video import Video, VideoError
from tests.synthetic_vod import LAYOUT, BroadcastPainter, Moment, make_icons, write_video

CHAMPIONS = [f"Champion{number:02}" for number in range(40)]
PICKS = {
    Side.BLUE: dict(zip(Role, CHAMPIONS[3:8], strict=True)),
    Side.RED: dict(zip(Role, CHAMPIONS[20:25], strict=True)),
}


class FakeLocator:
    def locate(self, minimap: Frame) -> list[tuple[str, float, float]]:
        return [(CHAMPIONS[3], 0.25, 0.75)]


def game() -> list[Moment]:
    """Ten seconds of draft, then forty of play with a replay in the middle."""
    played = [
        Moment(
            clock=1267 + second,
            gold=(38_700 + 100 * (second // 10), 41_000 + 700 * (second // 20)),
            kills=(7, 11 + second // 20),
            towers=(1, 7),
            dragons=(0, 1 + second // 30),
        )
        for second in range(40)
    ]
    return [Moment(None)] * 10 + played[:20] + [Moment(None)] * 6 + played[20:]


@pytest.fixture(scope="module")
def scan(tmp_path_factory: pytest.TempPathFactory) -> VodScan:
    folder = tmp_path_factory.mktemp("vod")
    catalog = make_icons(folder / "icons", CHAMPIONS)
    painter = BroadcastPainter(catalog, PICKS)
    write_video(folder / "game.mp4", (painter.paint(moment) for moment in game()))
    reader = BroadcastReader(LAYOUT.load(), catalog, FakeLocator())
    return reader.read(folder / "game.mp4", 0, None, None)


def test_recognises_every_champion_in_role_order(scan: VodScan) -> None:
    assert scan.picks == PICKS


def test_reads_the_scoreboard(scan: VodScan) -> None:
    timeline = build_timeline(scan.readings)
    first, last = timeline[0], timeline[-1]
    assert (first.video_second, first.clock) == (10, 1267)
    assert (first.blue.gold, first.blue.kills, first.blue.towers) == (38_700, 7, 1)
    assert (first.red.gold, first.red.kills, first.red.towers) == (41_000, 11, 7)
    assert (first.blue.dragons, first.red.dragons) == (0, 1)
    assert (last.red.gold, last.red.kills, last.red.dragons) == (41_700, 12, 2)


def test_looks_at_the_minimap_only_during_the_game(scan: VodScan) -> None:
    seconds = {sighting.video_second for sighting in scan.sightings}
    assert min(seconds) == 10
    assert not seconds & {30, 32, 34}


def test_a_video_without_a_game_asks_for_the_draft(tmp_path: Path) -> None:
    catalog = make_icons(tmp_path / "icons", CHAMPIONS)
    painter = BroadcastPainter(catalog, PICKS)
    write_video(tmp_path / "talk.mp4", (painter.paint(Moment(None)) for _ in range(4)))
    reader = BroadcastReader(LAYOUT.load(), catalog, FakeLocator())
    with pytest.raises(DraftNotRecognisedError):
        reader.read(tmp_path / "talk.mp4", 0, None, None)


def test_bad_videos_are_explained(tmp_path: Path) -> None:
    with pytest.raises(VideoError, match="no video"):
        Video(tmp_path / "missing.mp4")
    (tmp_path / "text.mp4").write_text("not a video")
    with pytest.raises(VideoError, match="could not be opened"):
        Video(tmp_path / "text.mp4")
