"""How likely each team is to win from here."""

import math
from dataclasses import dataclass

from league_analyst.domain.draft import Side
from league_analyst.domain.logistic import LogisticModel
from league_analyst.domain.timeline import Snapshot

EARLIEST_MINUTE = 10


def gold_feature(minute: float, gold_lead: float) -> tuple[float]:
    """The same lead means less as total gold grows, so it is scaled down over time.

    On 2025-2026 games, kills and more complex formulas predicted no better than this alone.
    shortcut: learned from minutes 10 to 25, so very long games rely on the same curve holding.
    """
    return (gold_lead / 1000 / math.sqrt(max(minute, EARLIEST_MINUTE) / 10),)


@dataclass(frozen=True)
class WinProbability:
    model: LogisticModel

    def of(self, side: Side, snapshot: Snapshot) -> float:
        return self.with_lead(side, snapshot.clock, snapshot.gold_lead)

    def with_lead(self, side: Side, clock: float, blue_lead: float) -> float:
        """The chance if blue's gold lead were this, at this moment."""
        blue = self.model.probability(gold_feature(clock / 60, blue_lead))
        return blue if side is Side.BLUE else 1 - blue

    def change(self, side: Side, before: Snapshot, after: Snapshot) -> float:
        return self.of(side, after) - self.of(side, before)
