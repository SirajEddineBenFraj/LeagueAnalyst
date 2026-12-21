from pathlib import Path

import pytest

from league_analyst.application.ports import Picks, VodScan
from league_analyst.application.review_vod import ReviewRequest, ReviewVod
from league_analyst.application.train import Knowledge
from league_analyst.domain.draft import Role, Side
from league_analyst.domain.draft_history import DraftHistory
from league_analyst.domain.hud import HudReading, TeamReading
from league_analyst.domain.logistic import LogisticModel, ModelQuality
from league_analyst.domain.minimap import Sighting
from league_analyst.domain.review import Verdict

PICKS = {side: {role: f"{side}-{role}" for role in Role} for side in Side}
QUALITY = ModelQuality(1, 1.0, 0.1, 0.7)
KNOWLEDGE = Knowledge(
    DraftHistory(), LogisticModel(0, (1, 1, 1, 1)), QUALITY, LogisticModel(0, (0.74,)), QUALITY
)


class FakeReader:
    """A scan of a game where red wins a fight at 15:40 and takes a tower."""

    def read(self, video: Path, start: float, end: float | None, picks: Picks | None) -> VodScan:
        readings = [HudReading(second, None, TeamReading(), TeamReading()) for second in range(9)]
        for second in range(0, 200, 2):
            fought, sieged = second >= 40, second >= 80
            readings.append(
                HudReading(
                    100 + second,
                    900 + second,
                    TeamReading(gold=30_000, kills=0, towers=0, dragons=0),
                    TeamReading(
                        gold=30_000 + 2000 * fought, kills=3 * fought, towers=int(sieged), dragons=0
                    ),
                )
            )
        sightings = (Sighting(138, "blue-top", 0.3, 0.3), Sighting(138, "Teemo", 0.3, 0.3))
        return VodScan(tuple(readings), sightings, picks or PICKS)


def test_reports_on_the_whole_game() -> None:
    teams = {Side.BLUE: "Gen.G", Side.RED: "Bilibili Gaming"}
    report = ReviewVod(FakeReader(), KNOWLEDGE)(ReviewRequest(Path("game.mp4"), teams))
    assert report.draft.blue.team == "Gen.G"
    assert len(report.timeline) == len(report.blue_win_probability) == 100
    assert report.blue_win_probability[-1] < report.blue_win_probability[0] == pytest.approx(0.5)
    (finding,) = report.findings
    assert (finding.side, finding.verdict) == (Side.RED, Verdict.GOOD)
    assert finding.video_second == 138
    assert [p.champion for p in report.timeline[20].positions] == ["blue-top"]
