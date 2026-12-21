"""Turns noisy scoreboard readings into one trustworthy timeline of the game."""

from collections.abc import Callable, Sequence
from dataclasses import dataclass

from league_analyst.domain.draft import Side
from league_analyst.domain.hud import HudReading, TeamReading
from league_analyst.domain.minimap import MinimapTracker, Position

CLOCK_TOLERANCE_SECONDS = 1.5
# The most each number can plausibly grow between two readings a few seconds apart.
LARGEST_STEP = {"gold": 4000, "kills": 5, "towers": 3, "dragons": 1}


class NoGameFoundError(ValueError):
    pass


@dataclass(frozen=True)
class TeamState:
    gold: int
    kills: int
    towers: int
    dragons: int
    barons: int = 0


@dataclass(frozen=True)
class PlayerState:
    champion: str
    side: Side
    level: int
    gold: int
    cs: int
    kills: int
    deaths: int
    assists: int
    alive: bool = True
    health: float = 1.0
    """The share that was left at the last reading."""
    items: tuple[int, ...] = ()


@dataclass(frozen=True)
class Snapshot:
    video_second: float
    clock: int
    blue: TeamState
    red: TeamState
    positions: tuple[Position, ...] = ()
    players: tuple[PlayerState, ...] = ()
    """Only known for replays. A broadcast shows team totals."""
    is_reading: bool = False
    """Everything was measured at this very moment, and nothing is estimated."""

    @property
    def gold_lead(self) -> int:
        """Blue minus red."""
        return self.blue.gold - self.red.gold

    @property
    def kill_lead(self) -> int:
        """Blue minus red."""
        return self.blue.kills - self.red.kills

    def side(self, side: Side) -> TeamState:
        return self.blue if side is Side.BLUE else self.red


def longest_chain[T](items: Sequence[T], can_follow: Callable[[T, T], bool]) -> list[T]:
    """The longest run of items, in order, where each one can follow the one before it.

    Mistakes contradict the many good readings around them, so they fall out of the chain.
    """
    if not items:
        return []
    lengths = [1] * len(items)
    previous = [-1] * len(items)
    for later in range(len(items)):
        for earlier in range(later):
            if lengths[earlier] >= lengths[later] and can_follow(items[earlier], items[later]):
                lengths[later] = lengths[earlier] + 1
                previous[later] = earlier
    index = max(range(len(items)), key=lengths.__getitem__)
    chain = []
    while index >= 0:
        chain.append(items[index])
        index = previous[index]
    return chain[::-1]


def build_timeline(
    readings: Sequence[HudReading], tracker: MinimapTracker | None = None
) -> tuple[Snapshot, ...]:
    """Keeps live play only: replays, pauses and misread clocks are left out.

    shortcut: finds the longest game in the footage, so trim a series to one game first.
    """
    live = longest_chain([r for r in readings if r.clock is not None], _is_live_play)
    if len(live) < 2:
        raise NoGameFoundError(
            "No running game clock was found. Check that the video shows the tournament "
            "scoreboard and that the layout matches this broadcast"
        )
    blue, red = (_team_states([getattr(r, side) for r in live]) for side in Side)
    return tuple(
        Snapshot(
            video_second=reading.video_second,
            clock=reading.clock or 0,
            blue=blue_state,
            red=red_state,
            positions=tracker.at(reading.video_second) if tracker else (),
        )
        for reading, blue_state, red_state in zip(live, blue, red, strict=True)
    )


def _is_live_play(earlier: HudReading, later: HudReading) -> bool:
    """The clock moves forward, and never faster than the video: cuts and pauses only add video."""
    assert earlier.clock is not None and later.clock is not None
    played = later.clock - earlier.clock
    watched = later.video_second - earlier.video_second
    return 0 < played <= watched + CLOCK_TOLERANCE_SECONDS


def _team_states(readings: Sequence[TeamReading]) -> list[TeamState]:
    columns = {
        name: _clean([getattr(reading, name) for reading in readings], step)
        for name, step in LARGEST_STEP.items()
    }
    return [
        TeamState(**{name: column[i] for name, column in columns.items()})
        for i in range(len(readings))
    ]


def _clean(values: Sequence[int | None], largest_step: int) -> list[int]:
    """These numbers never go down, so anything that breaks the climb was misread."""
    known = [(index, value) for index, value in enumerate(values) if value is not None]
    kept = dict(
        longest_chain(
            known,
            lambda a, b: a[1] <= b[1] <= a[1] + largest_step * (1 + (b[0] - a[0]) // 5),
        )
    )
    current = next(iter(kept.values()), 0)
    cleaned = []
    for index in range(len(values)):
        current = kept.get(index, current)
        cleaned.append(current)
    return cleaned


def snapshot_at(timeline: Sequence[Snapshot], clock: float) -> Snapshot:
    """The last snapshot at or before a moment of the game, or the first one there is."""
    earlier = [snapshot for snapshot in timeline if snapshot.clock <= clock]
    return earlier[-1] if earlier else timeline[0]
