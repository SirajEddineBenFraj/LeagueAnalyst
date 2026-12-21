"""Reports on a League of Legends replay file."""

from pathlib import Path
from typing import Protocol

from league_analyst.application.report import GameReport, Recording, build_report
from league_analyst.application.train import Knowledge
from league_analyst.domain.engagement import FightKnowledge


class ReplayReader(Protocol):
    def read(self, replay: Path) -> Recording: ...


class ReviewReplay:
    def __init__(
        self, reader: ReplayReader, knowledge: Knowledge, fights: FightKnowledge | None = None
    ) -> None:
        self._reader = reader
        self._knowledge = knowledge
        self._fights = fights

    def __call__(self, replay: Path) -> GameReport:
        return build_report(self._reader.read(replay), self._knowledge, self._fights)
