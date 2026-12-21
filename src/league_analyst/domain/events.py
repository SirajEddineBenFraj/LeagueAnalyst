"""What happened, and who did it."""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from enum import StrEnum
from itertools import pairwise

from league_analyst.domain.draft import Side
from league_analyst.domain.timeline import Snapshot


class EventKind(StrEnum):
    KILL = "kill"
    TOWER = "tower"
    INHIBITOR = "inhibitor"
    DRAGON = "dragon"
    BARON = "baron"
    HERALD = "herald"
    GRUB = "grub"


OBJECTIVES = tuple(kind for kind in EventKind if kind is not EventKind.KILL)
ON_SCOREBOARD = {
    EventKind.KILL: "kills",
    EventKind.TOWER: "towers",
    EventKind.DRAGON: "dragons",
}


@dataclass(frozen=True)
class Event:
    kind: EventKind
    side: Side
    """The team that got it."""
    count: int
    before: Snapshot
    after: Snapshot
    # The rest is only known for replays.
    killer: str | None = None
    victim: str | None = None
    assists: tuple[str, ...] = ()
    gold: int = 0
    x: float | None = None
    y: float | None = None

    @property
    def clock(self) -> int:
        return self.after.clock


def find_events(timeline: Sequence[Snapshot]) -> Iterator[Event]:
    """Reads events from the changes on the scoreboard, for games without a list of them."""
    for before, after in pairwise(timeline):
        for side in Side:
            for kind, name in ON_SCOREBOARD.items():
                gained = getattr(after.side(side), name) - getattr(before.side(side), name)
                if gained > 0:
                    yield Event(kind, side, gained, before, after)


def describe(events: Sequence[Event]) -> str:
    """'2 towers and 1 dragon'. Kills are left out."""
    totals = {kind: sum(e.count for e in events if e.kind is kind) for kind in OBJECTIVES}
    parts = [f"{n} {kind}{'s' if n > 1 else ''}" for kind, n in totals.items() if n]
    return join(parts)


def join(parts: Sequence[str]) -> str:
    """'a, b and c'."""
    return " and ".join([", ".join(parts[:-1]), parts[-1]] if len(parts) > 1 else parts)
