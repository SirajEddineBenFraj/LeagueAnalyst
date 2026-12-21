"""Learns from past professional games."""

import math
from collections.abc import Sequence
from dataclasses import dataclass

from league_analyst.application.ports import MatchHistory, ModelFitter
from league_analyst.domain.draft_history import DraftHistory
from league_analyst.domain.logistic import LogisticModel, ModelQuality

WARM_UP_SHARE = 0.2
HELD_OUT_SHARE = 0.2
MINIMUM_GAMES = 100

type Example = tuple[Sequence[float], bool]


class NotEnoughGamesError(ValueError):
    pass


@dataclass(frozen=True)
class DraftKnowledge:
    history: DraftHistory
    model: LogisticModel
    quality: ModelQuality


class TrainDraftModel:
    def __init__(self, source: MatchHistory, fitter: ModelFitter) -> None:
        self._source = source
        self._fitter = fitter

    def __call__(self) -> DraftKnowledge:
        matches = sorted(self._source.matches(), key=lambda match: match.played_at)
        if len(matches) < MINIMUM_GAMES:
            raise NotEnoughGamesError(
                f"Found {len(matches)} complete games, but at least {MINIMUM_GAMES} are needed"
            )
        history = DraftHistory()
        examples: list[Example] = []
        for match in matches:
            examples.append((history.features(match.draft).as_row(), match.blue_won))
            history.learn(match)
        examples = examples[int(len(examples) * WARM_UP_SHARE) :]
        model, quality = fit_and_check(examples, self._fitter)
        return DraftKnowledge(history, model, quality)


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
