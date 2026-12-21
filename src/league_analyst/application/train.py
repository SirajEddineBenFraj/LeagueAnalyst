"""Learns from past professional games."""

import math
from collections.abc import Sequence
from dataclasses import dataclass

from league_analyst.application.ports import BenchmarkSource, MatchHistory, ModelFitter
from league_analyst.domain.draft_history import DraftHistory
from league_analyst.domain.logistic import LogisticModel, ModelQuality
from league_analyst.domain.players import Benchmarks
from league_analyst.domain.win_probability import gold_feature

WARM_UP_SHARE = 0.2
HELD_OUT_SHARE = 0.2
MINIMUM_GAMES = 100

type Example = tuple[Sequence[float], bool]


class NotEnoughGamesError(ValueError):
    pass


@dataclass(frozen=True)
class Knowledge:
    history: DraftHistory
    draft_model: LogisticModel
    draft_quality: ModelQuality
    win_model: LogisticModel
    win_quality: ModelQuality
    benchmarks: Benchmarks


class TrainModels:
    def __init__(
        self, source: MatchHistory, benchmarks: BenchmarkSource, fitter: ModelFitter
    ) -> None:
        self._source = source
        self._benchmarks = benchmarks
        self._fitter = fitter

    def __call__(self) -> Knowledge:
        matches = sorted(self._source.matches(), key=lambda match: match.played_at)
        if len(matches) < MINIMUM_GAMES:
            raise NotEnoughGamesError(
                f"Found {len(matches)} complete games, but at least {MINIMUM_GAMES} are needed"
            )
        history = DraftHistory()
        drafts: list[Example] = []
        for match in matches:
            drafts.append((history.features(match.draft).as_row(), match.blue_won))
            history.learn(match)
        moments: list[Example] = [
            (gold_feature(point.minute, point.gold_lead), match.blue_won)
            for match in matches
            for point in match.checkpoints
        ]
        if not moments:
            raise NotEnoughGamesError("None of these games has gold numbers by minute")
        return Knowledge(
            history,
            *fit_and_check(drafts[int(len(drafts) * WARM_UP_SHARE) :], self._fitter),
            *fit_and_check(moments, self._fitter),
            self._benchmarks.benchmarks(),
        )


def fit_and_check(
    examples: Sequence[Example], fitter: ModelFitter
) -> tuple[LogisticModel, ModelQuality]:
    """Measures on the most recent games, then fits again on all of them."""
    split = int(len(examples) * (1 - HELD_OUT_SHARE))
    trial = _fit(examples[:split], fitter)
    average = math.fsum(won for _, won in examples[:split]) / split
    held_out = [(trial.probability(row), won) for row, won in examples[split:]]
    quality = ModelQuality(
        games=len(held_out),
        accuracy=sum((p > 0.5) == won for p, won in held_out) / len(held_out),
        log_loss=_log_loss(held_out),
        baseline_log_loss=_log_loss([(average, won) for _, won in held_out]),
    )
    return _fit(examples, fitter), quality


def _fit(examples: Sequence[Example], fitter: ModelFitter) -> LogisticModel:
    return fitter.fit([row for row, _ in examples], [won for _, won in examples])


def _log_loss(predictions: Sequence[tuple[float, bool]]) -> float:
    return -math.fsum(math.log(p if won else 1 - p) for p, won in predictions) / len(predictions)
