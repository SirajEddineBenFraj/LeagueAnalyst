"""Watches a VOD and reports on the draft, the game and the decisions in it."""

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from league_analyst.application.ports import Picks, VodReader
from league_analyst.application.report import GameReport, Recording, build_report
from league_analyst.application.train import Knowledge
from league_analyst.domain.draft import Draft, Side, TeamDraft
from league_analyst.domain.minimap import MinimapTracker
from league_analyst.domain.timeline import build_timeline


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
        return build_report(Recording(draft, timeline, video=str(request.video)), self._knowledge)
