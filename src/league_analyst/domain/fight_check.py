"""Judges every fight of a game by what was known before it started."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass

from league_analyst.domain.draft import Side
from league_analyst.domain.engagement import (
    AVOID,
    FRESH_SECONDS,
    HOMES,
    TAKE,
    Engagement,
    Fighter,
    FightJudge,
    Standoff,
    assess,
    equip,
    features_without_positions,
)
from league_analyst.domain.events import Event
from league_analyst.domain.fights import Fight, find_fights
from league_analyst.domain.minimap import describe_place
from league_analyst.domain.stats import Armory
from league_analyst.domain.timeline import Snapshot

SMALLEST_FIGHT = 2
"""Deaths. A single death is a catch or a duel, and not a decision for the team."""


@dataclass(frozen=True)
class FightCheck:
    clock: int
    video_second: float
    place: str | None
    kills: dict[Side, int]
    winner: Side | None
    chances: dict[Side, float]
    lessons: dict[Side, str]
    engagements: dict[Side, Engagement]
    """Empty when nobody's position was known shortly before the fight."""
    fighters: tuple[Fighter, ...]


def check_fights(
    timeline: Sequence[Snapshot], events: Iterable[Event], judge: FightJudge
) -> tuple[FightCheck, ...]:
    readings = [snapshot for snapshot in timeline if snapshot.is_reading]
    checks = []
    for fight in find_fights(events):
        if sum(fight.kills.values()) < SMALLEST_FIGHT:
            continue
        start = fight.before.clock
        known = [reading for reading in readings if reading.clock <= start]
        if known:
            checks.append(_check(fight, known[-1], judge))
    return tuple(checks)


def _check(fight: Fight, reading: Snapshot, judge: FightJudge) -> FightCheck:
    knowledge = judge.knowledge
    standoff = standoff_at(reading, judge.armory)
    start = fight.before.clock
    engagements = {}
    if start - reading.clock <= FRESH_SECONDS:
        found = {side: assess(side, standoff, knowledge.model) for side in Side}
        engagements = {side: engagement for side, engagement in found.items() if engagement}
    if engagements:
        blue = engagements[Side.BLUE].chance
    else:
        blue = knowledge.without_positions.probability(features_without_positions(standoff))
    chances = {Side.BLUE: blue, Side.RED: 1 - blue}
    spot = engagements[Side.BLUE].spot if engagements else None
    return FightCheck(
        clock=start,
        video_second=fight.before.video_second,
        place=describe_place(*spot) if spot else None,
        kills=fight.kills,
        winner=fight.winner,
        chances=chances,
        lessons={side: _lesson(chances[side], fight.winner, side) for side in Side},
        engagements=engagements,
        fighters=standoff.fighters if engagements else (),
    )


def _lesson(chance: float, winner: Side | None, side: Side) -> str:
    """Separates a bad decision from bad luck or bad execution."""
    won, lost = winner is side, winner is side.opponent
    if chance >= TAKE:
        if lost:
            return "The right fight to take, so look at how it was played"
        return "The right fight to take"
    if chance <= AVOID:
        if won:
            return "It worked, but fights like this are usually lost"
        return "A fight to avoid. The odds were bad before it started"
    return "An even fight, decided by how it was played"


def standoff_at(snapshot: Snapshot, armory: Armory) -> Standoff:
    places = {position.champion: position for position in snapshot.positions}
    fighters = []
    for player in snapshot.players:
        place = places.get(player.champion)
        present = place and player.alive
        x, y = (place.x, place.y) if place else HOMES[player.side]
        fighter = Fighter(
            player.champion,
            player.side,
            player.level,
            player.health if present else 0.0,
            x,
            y,
            player.items,
        )
        fighters.append(equip(fighter, armory))
    return Standoff(snapshot.clock, tuple(fighters))
