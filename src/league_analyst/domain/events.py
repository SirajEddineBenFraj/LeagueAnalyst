"""What happened, and who did it, read from the changes on the scoreboard."""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from enum import StrEnum
from itertools import pairwise

from league_analyst.domain.draft import Side
from league_analyst.domain.timeline import Snapshot


class EventKind(StrEnum):
    KILL = "kill"
    TOWER = "tower"
    DRAGON = "dragon"


OBJECTIVES = (EventKind.TOWER, EventKind.DRAGON)


@dataclass(frozen=True)
class Event:
    kind: EventKind
    side: Side
    """The team that got it."""
    count: int
    before: Snapshot
    after: Snapshot

    @property
    def clock(self) -> int:
        return self.after.clock


def find_events(timeline: Sequence[Snapshot]) -> Iterator[Event]:
    for before, after in pairwise(timeline):
        for side in Side:
            for kind in EventKind:
                name = f"{kind}s"
                gained = getattr(after.side(side), name) - getattr(before.side(side), name)
                if gained > 0:
                    yield Event(kind, side, gained, before, after)
