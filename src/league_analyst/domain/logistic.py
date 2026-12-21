"""A probability model small enough to read: a weighted sum squeezed between 0 and 1."""

import math
from collections.abc import Sequence
from dataclasses import dataclass


def sigmoid(value: float) -> float:
    return 1 / (1 + math.exp(-max(-500.0, min(500.0, value))))


@dataclass(frozen=True)
class LogisticModel:
    intercept: float
    weights: tuple[float, ...]

    def probability(self, features: Sequence[float]) -> float:
        pairs = zip(self.weights, features, strict=True)
        return sigmoid(self.intercept + sum(weight * value for weight, value in pairs))


@dataclass(frozen=True)
class ModelQuality:
    """How a model did on games it had not seen, next to always guessing the average."""

    games: int
    accuracy: float
    log_loss: float
    baseline_log_loss: float

    @property
    def beats_baseline(self) -> bool:
        return self.log_loss < self.baseline_log_loss
