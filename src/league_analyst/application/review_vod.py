"""Watches a VOD and reports on the draft, the game and the decisions in it."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from league_analyst.application.ports import Picks, VodReader
from league_analyst.application.train import Knowledge
from league_analyst.domain.draft import Draft, Side, TeamDraft
from league_analyst.domain.draft_report import DraftReport, evaluate_draft
from league_analyst.domain.minimap import MinimapTracker
from league_analyst.domain.review import Finding, Game, review_game
from league_analyst.domain.timeline import Snapshot, build_timeline
from league_analyst.domain.win_probability import WinProbability


@dataclass(frozen=True)
class GameReport:
    video: str
    draft: DraftReport
    timeline: tuple[Snapshot, ...]
    blue_win_probability: tuple[float, ...]
    """One value for each snapshot of the timeline."""
    findings: tuple[Finding, ...]


@dataclass(frozen=True)
class ReviewRequest:
    video: Path
    teams: Mapping[Side, str]
    picks: Picks | None = None
    start: float = 0.0
    end: float | None = None


class ReviewVod:
    def __init__(self, reader: VodReader, knowledge: Knowledge) -> None:
        self._reader = reader
        self._knowledge = knowledge

    def __call__(self, request: ReviewRequest) -> GameReport:
        scan = self._reader.read(request.video, request.start, request.end, request.picks)
        rosters = self._knowledge.history.rosters
        draft = Draft(
            *(
                TeamDraft(
                    request.teams[side], scan.picks[side], rosters.get(request.teams[side], {})
                )
                for side in Side
            )
        )
        sides = {champion: side for side in Side for champion in scan.picks[side].values()}
        timeline = build_timeline(scan.readings, MinimapTracker(scan.sightings, sides))
        win = WinProbability(self._knowledge.win_model)
        return GameReport(
            video=str(request.video),
            draft=evaluate_draft(draft, self._knowledge.history, self._knowledge.draft_model),
            timeline=timeline,
            blue_win_probability=tuple(win.of(Side.BLUE, snapshot) for snapshot in timeline),
            findings=review_game(Game.from_timeline(timeline, win)),
        )
