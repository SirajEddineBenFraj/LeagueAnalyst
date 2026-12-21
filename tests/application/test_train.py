import pytest

from league_analyst.application.train import NotEnoughGamesError, TrainDraftModel
from league_analyst.domain.match import Match
from league_analyst.infrastructure.sklearn_fitter import SklearnFitter
from tests.builders import simulated_season


class FakeHistory:
    def __init__(self, matches: list[Match]) -> None:
        self._matches = matches

    def matches(self) -> list[Match]:
        return self._matches


def test_learns_something_real_and_measures_it_on_unseen_games() -> None:
    knowledge = TrainDraftModel(FakeHistory(simulated_season(3000)), SklearnFitter())()
    assert knowledge.quality.games == 480
    assert knowledge.quality.beats_baseline
    assert knowledge.quality.accuracy > 0.6
    rating_weight = knowledge.model.weights[0]
    assert rating_weight > 0


def test_order_of_the_input_does_not_matter() -> None:
    season = simulated_season(300)
    forwards = TrainDraftModel(FakeHistory(season), SklearnFitter())()
    backwards = TrainDraftModel(FakeHistory(season[::-1]), SklearnFitter())()
    assert forwards.model == backwards.model


def test_refuses_to_learn_from_a_handful_of_games() -> None:
    with pytest.raises(NotEnoughGamesError, match="at least 100"):
        TrainDraftModel(FakeHistory(simulated_season(20)), SklearnFitter())()
