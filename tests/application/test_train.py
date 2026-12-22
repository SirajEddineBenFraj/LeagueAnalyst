import pytest

from league_analyst.application.train import Knowledge, NotEnoughGamesError, TrainModels
from league_analyst.domain.match import Match
from league_analyst.domain.players import Benchmarks
from league_analyst.infrastructure.sklearn_fitter import SklearnFitter
from tests.builders import simulated_season


class FakeHistory:
    def __init__(self, matches: list[Match]) -> None:
        self._matches = matches

    def matches(self) -> list[Match]:
        return self._matches

    def benchmarks(self) -> Benchmarks:
        return Benchmarks({})


def train(matches: list[Match]) -> Knowledge:
    source = FakeHistory(matches)
    return TrainModels(source, source, SklearnFitter())()


def test_learns_something_real_and_measures_it_on_unseen_games() -> None:
    knowledge = train(simulated_season(3000))
    assert knowledge.draft_quality.games == 480
    assert knowledge.draft_quality.beats_baseline
    assert knowledge.draft_quality.accuracy > 0.6
    assert knowledge.draft_model.weights[0] > 0
    assert knowledge.win_quality.beats_baseline
    assert knowledge.win_model.weights[0] > 0
    # Five guesses out of forty champions would find one in eight by luck.
    assert knowledge.habit_quality.picks > 0.2
    assert knowledge.habit_quality.drafts >= 300
    # What it says and what happens go up together.
    promises = knowledge.draft_quality.promises
    assert [p.said for p in promises] == sorted(p.said for p in promises)
    assert promises[-1].happened - promises[0].happened > 0.25
    assert knowledge.newest == simulated_season(3000)[-1].played_at


def test_order_of_the_input_does_not_matter() -> None:
    season = simulated_season(300)
    forwards = train(season)
    backwards = train(season[::-1])
    assert forwards.draft_model == backwards.draft_model
    assert forwards.win_model == backwards.win_model


def test_a_game_in_two_files_counts_once() -> None:
    season = simulated_season(300)
    assert train([*season, *season[:50]]).history.games == 300


def test_refuses_to_learn_from_a_handful_of_games() -> None:
    with pytest.raises(NotEnoughGamesError, match="at least 100"):
        train(simulated_season(20))
