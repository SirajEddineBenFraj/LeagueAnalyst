"""Where champions are. Coordinates run from 0 to 1, starting at the top left of the minimap."""

import math
from bisect import bisect_right
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from league_analyst.domain.draft import Side

LANDMARKS = {
    "Baron pit": (0.33, 0.28),
    "Dragon pit": (0.69, 0.70),
    "top lane": (0.10, 0.12),
    "mid lane": (0.50, 0.50),
    "bot lane": (0.90, 0.88),
    "blue base": (0.10, 0.90),
    "red base": (0.90, 0.10),
    "blue top side": (0.18, 0.45),
    "blue bot side": (0.52, 0.80),
    "red top side": (0.50, 0.20),
    "red bot side": (0.82, 0.55),
}


@dataclass(frozen=True)
class Sighting:
    video_second: float
    champion: str
    x: float
    y: float


@dataclass(frozen=True)
class Position:
    champion: str
    side: Side
    x: float
    y: float

    def distance_to(self, x: float, y: float) -> float:
        return math.hypot(self.x - x, self.y - y)


class MinimapTracker:
    """Answers "where was everyone?", bridging moments when an icon was hidden or missed."""

    def __init__(
        self, sightings: Iterable[Sighting], sides: dict[str, Side], max_age: float = 8.0
    ) -> None:
        self._sides = sides
        self._max_age = max_age
        self._seen: dict[str, list[Sighting]] = defaultdict(list)
        for sighting in sorted(sightings, key=lambda s: s.video_second):
            if sighting.champion in sides:
                self._seen[sighting.champion].append(sighting)

    def at(self, video_second: float) -> tuple[Position, ...]:
        positions = []
        for champion, seen in self._seen.items():
            index = bisect_right(seen, video_second, key=lambda s: s.video_second) - 1
            if index >= 0 and video_second - seen[index].video_second <= self._max_age:
                last = seen[index]
                positions.append(Position(champion, self._sides[champion], last.x, last.y))
        return tuple(positions)


def describe_place(x: float, y: float) -> str:
    return min(LANDMARKS, key=lambda name: math.dist((x, y), LANDMARKS[name]))
