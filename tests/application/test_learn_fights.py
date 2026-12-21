import random
from dataclasses import replace
from pathlib import Path

import pytest

from league_analyst.application.learn_fights import LearnFights, PastFight
from league_analyst.application.train import NotEnoughGamesError
from league_analyst.domain.draft import Side
from league_analyst.domain.engagement import Fighter, Standoff
from league_analyst.domain.pro_games import ProGame
from league_analyst.domain.stats import Armory
from league_analyst.infrastructure.pro_fights import ProFights, read_fights
from league_analyst.infrastructure.sklearn_fitter import SklearnFitter
from tests.infrastructure.test_pro_library import sample
from tests.riot_samples import riot_match, riot_timeline


class History:
    """Fights where the team with more people present usually wins."""

    def __init__(self, count: int) -> None:
        self._count = count

    def fights(self) -> list[PastFight]:
        chance = random.Random(1)
        found = []
        for number in range(self._count):
            blue, red = chance.randint(1, 5), chance.randint(1, 5)
            fighters = [Fighter(f"B{n}", Side.BLUE, 9, 1, 0.5, 0.5) for n in range(blue)]
            fighters += [Fighter(f"R{n}", Side.RED, 9, 1, 0.5, 0.5) for n in range(red)]
            won = blue + chance.gauss(0, 1) > red
            standoff = Standoff(1200, tuple(fighters))
            found.append(PastFight(standoff, 10 if number % 2 else 50, won))
        return found


def test_learns_that_numbers_matter() -> None:
    knowledge = LearnFights(History(1500), SklearnFitter())()
    assert knowledge.model.weights[0] > 0.5
    assert knowledge.quality.accuracy > 0.75
    assert knowledge.quality.games == 150
    assert knowledge.quality_without_positions.games == 300


def test_needs_enough_fights() -> None:
    with pytest.raises(NotEnoughGamesError, match="usable fights"):
        LearnFights(History(50), SklearnFitter())()


def test_reads_fights_from_a_riot_timeline() -> None:
    (fight,) = read_fights(riot_match(), riot_timeline(), Armory())
    assert fight.blue_won
    assert fight.seconds_later == pytest.approx(20, abs=1)
    assert fight.standoff.clock == 600
    assert len(fight.standoff.fighters) == 10


def test_collects_only_what_is_missing(tmp_path: Path) -> None:
    class Wiki:
        folder = tmp_path
        asked: list[str] = []  # noqa: RUF012

        def has_match(self, name: str) -> bool:
            return name.endswith("1")

        def collect(self, *names: str) -> int:
            self.asked += names
            return len(names)

    games = [_official(n) for n in range(1, 6)]
    wiki = Wiki()
    assert list(ProFights(wiki, games, Armory()).collect(4)) == [4, 1]  # type: ignore[arg-type]
    assert wiki.asked == ["LOLTMNT_5", "LOLTMNT_4", "LOLTMNT_3", "LOLTMNT_2"]
    assert list(ProFights(wiki, games[:1], Armory()).collect(4)) == []  # type: ignore[arg-type]
    assert list(ProFights(wiki, games, Armory()).collect(0)) == []  # type: ignore[arg-type]


def _official(number: int) -> ProGame:
    return replace(sample(number), game_id=f"LOLTMNT_{number}")
