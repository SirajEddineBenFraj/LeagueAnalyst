"""Reports on any professional game, with its official broadcast."""

from typing import Protocol

from league_analyst.application.report import GameReport, Recording, build_report
from league_analyst.application.train import Knowledge
from league_analyst.domain.engagement import FightKnowledge
from league_analyst.domain.pro_games import ProGame


class ProReader(Protocol):
    def read(self, game: ProGame) -> Recording: ...


class ReviewProGame:
    def __init__(
        self, reader: ProReader, knowledge: Knowledge, fights: FightKnowledge | None = None
    ) -> None:
        self._reader = reader
        self._knowledge = knowledge
        self._fights = fights

    def __call__(self, game: ProGame) -> GameReport:
        return build_report(self._reader.read(game), self._knowledge, self._fights)
