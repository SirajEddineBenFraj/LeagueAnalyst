"""What the use cases need from the outside world."""

from collections.abc import Iterable, Sequence
from typing import Protocol

from league_analyst.domain.logistic import LogisticModel
from league_analyst.domain.match import Match


class MatchHistory(Protocol):
    def matches(self) -> Iterable[Match]: ...


class ModelFitter(Protocol):
    def fit(self, rows: Sequence[Sequence[float]], outcomes: Sequence[bool]) -> LogisticModel: ...
