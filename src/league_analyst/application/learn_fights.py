"""Learns from professional fights which ones are won."""

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Protocol

from league_analyst.application.ports import ModelFitter
from league_analyst.application.train import Example, NotEnoughGamesError, fit_and_check
from league_analyst.domain.engagement import (
    FRESH_SECONDS,
    FightKnowledge,
    Standoff,
    features,
    features_without_positions,
    find_spot,
)

MINIMUM_FIGHTS = 200


@dataclass(frozen=True)
class PastFight:
    standoff: Standoff
    seconds_later: float
    """From the last known positions until the first death."""
    blue_won: bool


class FightHistory(Protocol):
    def fights(self) -> Iterable[PastFight]:
        """Oldest first, so that the check uses the newest."""
        ...


class LearnFights:
    def __init__(self, history: FightHistory, fitter: ModelFitter) -> None:
        self._history = history
        self._fitter = fitter

    def __call__(self) -> FightKnowledge:
        fights = list(self._history.fights())
        placed = list(_with_positions(fights))
        if len(placed) < MINIMUM_FIGHTS:
            raise NotEnoughGamesError(
                f"Found {len(placed)} usable fights, but at least {MINIMUM_FIGHTS} are needed"
            )
        unplaced = [(features_without_positions(f.standoff), f.blue_won) for f in fights]
        return FightKnowledge(
            *fit_and_check(placed, self._fitter), *fit_and_check(unplaced, self._fitter)
        )


def _with_positions(fights: Iterable[PastFight]) -> Iterator[Example]:
    for fight in fights:
        spot = find_spot(fight.standoff.fighters)
        if spot and fight.seconds_later <= FRESH_SECONDS:
            yield features(fight.standoff, spot), fight.blue_won
