"""Splits a game into moments and measures how far each one moved the win chance."""

from collections.abc import Sequence
from dataclasses import dataclass

from league_analyst.domain.draft import Side
from league_analyst.domain.events import OBJECTIVES, Event, EventKind, describe
from league_analyst.domain.fights import find_presence
from league_analyst.domain.timeline import Snapshot, snapshot_at
from league_analyst.domain.win_probability import WinProbability

LONGEST_GAP_SECONDS = 30
SETTLING_SECONDS = 10


@dataclass(frozen=True)
class Stake:
    """What a fight put at risk. Every number is blue's chance to win the game.

    The other outcome is the same fight with its gold going the other way.
    """

    before: float
    if_blue_wins: float
    if_red_wins: float

    def needed(self, side: Side) -> float:
        """How often this side had to win the fight for taking it to be worth it."""
        at_stake = self.if_blue_wins - self.if_red_wins
        blue = (self.before - self.if_red_wins) / at_stake if at_stake else 0.5
        return blue if side is Side.BLUE else 1 - blue


@dataclass(frozen=True)
class Moment:
    start: int
    end: int
    video_second: float
    before: float
    """Blue's chance to win, going in."""
    after: float
    kills: dict[Side, int]
    objectives: dict[Side, str]
    place: str | None
    stake: Stake | None

    @property
    def swing(self) -> float:
        return self.after - self.before

    @property
    def gained_by(self) -> Side:
        return Side.BLUE if self.swing >= 0 else Side.RED


@dataclass(frozen=True)
class Breakdown:
    """Where the winner's advantage came from, as changes in blue's chance."""

    start: float
    fights: float
    objectives: float
    farming: float
    """Everything between the moments: minions, jungle camps, plates and assists."""


def stake_of(win: WinProbability, before: Snapshot, after: Snapshot) -> Stake:
    now = win.of(Side.BLUE, before)
    shift = after.gold_lead - before.gold_lead
    outcomes = [
        win.with_lead(Side.BLUE, after.clock, before.gold_lead + sign * abs(shift))
        for sign in (1, -1)
    ]
    return Stake(now, *outcomes)


def find_moments(
    timeline: Sequence[Snapshot], events: Sequence[Event], win: WinProbability
) -> tuple[Moment, ...]:
    groups: list[list[Event]] = []
    for event in sorted(events, key=lambda e: e.clock):
        if groups and event.clock - groups[-1][-1].clock <= LONGEST_GAP_SECONDS:
            groups[-1].append(event)
        else:
            groups.append([event])
    return tuple(_moment(group, timeline, win) for group in groups)


def _moment(events: Sequence[Event], timeline: Sequence[Snapshot], win: WinProbability) -> Moment:
    before = events[0].before
    after = snapshot_at(timeline, events[-1].clock + SETTLING_SECONDS)
    fought = [event for event in events if event.kind is EventKind.KILL]
    presence = find_presence(fought[0].before.positions) if fought else None
    return Moment(
        start=before.clock,
        end=after.clock,
        video_second=before.video_second,
        before=win.of(Side.BLUE, before),
        after=win.of(Side.BLUE, after),
        kills={side: sum(e.count for e in fought if e.side is side) for side in Side},
        objectives={
            side: describe([e for e in events if e.side is side and e.kind in OBJECTIVES])
            for side in Side
        },
        place=presence.place if presence else None,
        stake=stake_of(win, before, after) if fought else None,
    )


def break_down(
    timeline: Sequence[Snapshot], moments: Sequence[Moment], win: WinProbability
) -> Breakdown:
    start, end = (win.of(Side.BLUE, timeline[index]) for index in (0, -1))
    fights = sum(moment.swing for moment in moments if any(moment.kills.values()))
    objectives = sum(moment.swing for moment in moments if not any(moment.kills.values()))
    return Breakdown(start, fights, objectives, end - start - fights - objectives)
