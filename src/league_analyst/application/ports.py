"""What the use cases need from the outside world."""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

from league_analyst.domain.draft import Role, Side
from league_analyst.domain.hud import HudReading
from league_analyst.domain.logistic import LogisticModel
from league_analyst.domain.match import Match
from league_analyst.domain.minimap import Sighting
from league_analyst.domain.players import Benchmarks

type Picks = Mapping[Side, Mapping[Role, str]]


class MatchHistory(Protocol):
    def matches(self) -> Iterable[Match]: ...


class BenchmarkSource(Protocol):
    def benchmarks(self) -> Benchmarks: ...


class ModelFitter(Protocol):
    def fit(self, rows: Sequence[Sequence[float]], outcomes: Sequence[bool]) -> LogisticModel: ...


@dataclass(frozen=True)
class VodScan:
    readings: tuple[HudReading, ...]
    sightings: tuple[Sighting, ...]
    picks: Picks


class VodReader(Protocol):
    def read(self, video: Path, start: float, end: float | None, picks: Picks | None) -> VodScan:
        """Without `picks`, the champions are recognised from the video."""
        ...
