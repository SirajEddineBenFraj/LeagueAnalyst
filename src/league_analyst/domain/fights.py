"""Groups kills that happen close together into fights."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from league_analyst.domain.draft import Side
from league_analyst.domain.events import Event, EventKind
from league_analyst.domain.minimap import Position, describe_place
from league_analyst.domain.timeline import Snapshot

LONGEST_GAP_SECONDS = 15
# About 2,200 units, a little more than the range of the longest basic abilities.
FIGHT_RADIUS = 0.15
TEAM_SIZE = 5


@dataclass(frozen=True)
class Presence:
    """Who was at the fight. The minimap can miss champions, so those are counted separately."""

    place: str
    present: dict[Side, int]
    unseen: dict[Side, int]

    def is_outnumbered(self, side: Side) -> bool:
        """True only if it holds even when every unseen teammate was there."""
        return self.present[side] + self.unseen[side] < self.present[side.opponent]


@dataclass(frozen=True)
class Fight:
    before: Snapshot
    after: Snapshot
    kills: dict[Side, int]
    presence: Presence | None

    def margin(self, side: Side) -> int:
        return self.kills[side] - self.kills[side.opponent]

    @property
    def winner(self) -> Side | None:
        margin = self.margin(Side.BLUE)
        return None if margin == 0 else Side.BLUE if margin > 0 else Side.RED


def find_fights(events: Iterable[Event]) -> list[Fight]:
    groups: list[list[Event]] = []
    for event in events:
        if event.kind is not EventKind.KILL:
            continue
        if groups and event.clock - groups[-1][-1].clock <= LONGEST_GAP_SECONDS:
            groups[-1].append(event)
        else:
            groups.append([event])
    return [_fight(group) for group in groups]


def _fight(kills: Sequence[Event]) -> Fight:
    before = kills[0].before
    return Fight(
        before=before,
        after=kills[-1].after,
        kills={side: sum(kill.count for kill in kills if kill.side is side) for side in Side},
        presence=find_presence(before.positions),
    )


def find_presence(positions: Sequence[Position]) -> Presence | None:
    """Takes the busiest spot where both teams are, or None if they are not near each other."""
    best: tuple[int, int] = (0, 0)
    found = None
    for centre in positions:
        near = [p for p in positions if p.distance_to(centre.x, centre.y) <= FIGHT_RADIUS]
        present = {side: sum(p.side is side for p in near) for side in Side}
        size = (min(present.values()), len(near))
        if size[0] > 0 and size > best:
            best = size
            seen = {side: sum(p.side is side for p in positions) for side in Side}
            found = Presence(
                place=describe_place(centre.x, centre.y),
                present=present,
                unseen={side: TEAM_SIZE - seen[side] for side in Side},
            )
    return found
