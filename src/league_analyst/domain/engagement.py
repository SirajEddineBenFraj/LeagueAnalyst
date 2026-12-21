"""How likely a team is to win a fight that starts now, and what would make it better.

Learned from professional fights. Four facts predicted the winner of unseen ones: who can arrive,
with how much health, gold and levels, and whose half of the map it is. Tight formations, carries
standing behind, surrounding, unspent gold and ultimates were tried too, and added nothing that
could be measured, so no advice is given on them.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass, replace
from statistics import mean

from league_analyst.domain.draft import Side
from league_analyst.domain.logistic import LogisticModel, ModelQuality
from league_analyst.domain.win_probability import gold_feature

CLOSE = 0.15
"""Everyone within this distance is part of the fight. The map is 1 wide."""
FAR = 0.45
"""Beyond this, a player arrives too late to matter."""
SPEED = 0.02
"""Map widths per second: about 370 units a second, and a fifth longer than a straight line."""
FRESH_SECONDS = 20
"""Older positions made predictions worse than having none."""
HEALTHY = 0.8
WORTH_SAYING = 0.02
TAKE = 0.55
AVOID = 0.42
HOMES = {Side.BLUE: (0.08, 0.92), Side.RED: (0.92, 0.08)}


@dataclass(frozen=True)
class Fighter:
    champion: str
    side: Side
    level: int
    health: float
    """From 0 to 1."""
    x: float
    y: float


@dataclass(frozen=True)
class Standoff:
    """Everyone alive, just before a possible fight."""

    clock: int
    blue_gold_lead: int
    blue_level_lead: int
    """Over all ten players, including the dead."""
    fighters: tuple[Fighter, ...]


@dataclass(frozen=True)
class FightKnowledge:
    model: LogisticModel
    quality: ModelQuality
    without_positions: LogisticModel
    quality_without_positions: ModelQuality


@dataclass(frozen=True)
class Arrival:
    champion: str
    side: Side
    share: float
    """1 for someone who is there, down to 0 for someone who can't make it."""
    seconds: int


@dataclass(frozen=True)
class Option:
    """One change, and the chance it would lead to."""

    what: str
    chance: float
    gain: float
    seconds: int | None = None
    champion: str | None = None


@dataclass(frozen=True)
class Engagement:
    side: Side
    chance: float
    verdict: str
    spot: tuple[float, float]
    arrivals: tuple[Arrival, ...]
    options: tuple[Option, ...]
    """The best change first."""
    ceiling: float
    """The chance with everyone there and healthy."""


def find_spot(fighters: Sequence[Fighter]) -> tuple[float, float] | None:
    """The middle of the busiest place where both teams are. None if they are far apart."""
    best, size = None, (0, 0)
    for centre in fighters:
        near = [f for f in fighters if math.dist((f.x, f.y), (centre.x, centre.y)) < CLOSE]
        blue = sum(fighter.side is Side.BLUE for fighter in near)
        found = min(blue, len(near) - blue), len(near)
        if found[0] and found > size:
            best, size = near, found
    return (mean(f.x for f in best), mean(f.y for f in best)) if best else None


def share_of(fighter: Fighter, spot: tuple[float, float]) -> float:
    distance = math.dist((fighter.x, fighter.y), spot)
    return min(1.0, max(0.0, 1 - (distance - CLOSE) / (FAR - CLOSE)))


def features(standoff: Standoff, spot: tuple[float, float]) -> tuple[float, ...]:
    """Blue minus red."""
    strength = sum(
        share_of(fighter, spot) * fighter.health * (1 if fighter.side is Side.BLUE else -1)
        for fighter in standoff.fighters
    )
    home = math.dist(spot, HOMES[Side.RED]) - math.dist(spot, HOMES[Side.BLUE])
    return (strength, *features_without_positions(standoff), home)


def features_without_positions(standoff: Standoff) -> tuple[float, float]:
    (gold,) = gold_feature(standoff.clock / 60, standoff.blue_gold_lead)
    return gold, standoff.blue_level_lead


def chance_of(
    side: Side, standoff: Standoff, spot: tuple[float, float], model: LogisticModel
) -> float:
    blue = model.probability(features(standoff, spot))
    return blue if side is Side.BLUE else 1 - blue


def assess(
    side: Side, standoff: Standoff, model: LogisticModel, spot: tuple[float, float] | None = None
) -> Engagement | None:
    """None when the teams are nowhere near each other."""
    spot = spot or find_spot(standoff.fighters)
    if spot is None:
        return None
    here = spot
    now = chance_of(side, standoff, here, model)

    def with_changes(changed: dict[str, Fighter]) -> float:
        fighters = tuple(changed.get(f.champion, f) for f in standoff.fighters)
        return chance_of(side, replace(standoff, fighters=fighters), here, model)

    options, best = [], {}
    for fighter in standoff.fighters:
        arrived = replace(fighter, x=here[0], y=here[1])
        away = _seconds_away(fighter, here)
        if fighter.side is not side:
            if away:
                chance = with_changes({fighter.champion: arrived})
                what = f"Start before {fighter.champion} arrives. Waiting would cost you"
                options.append(Option(what, chance, now - chance, away, fighter.champion))
            continue
        best[fighter.champion] = replace(arrived, health=1.0)
        if away:
            chance = with_changes({fighter.champion: arrived})
            what = f"Wait for {fighter.champion}"
            options.append(Option(what, chance, chance - now, away, fighter.champion))
        if fighter.health < HEALTHY:
            chance = with_changes({fighter.champion: replace(fighter, health=1.0)})
            what = f"Let {fighter.champion} heal first, from {fighter.health:.0%} health"
            options.append(Option(what, chance, chance - now, None, fighter.champion))
    home = _towards_home(here, side)
    moved = tuple(
        replace(f, x=f.x + home[0] - here[0], y=f.y + home[1] - here[1]) for f in standoff.fighters
    )
    closer = chance_of(side, replace(standoff, fighters=moved), home, model)
    options.append(Option("Take the fight closer to your base", closer, closer - now))
    return Engagement(
        side=side,
        chance=now,
        verdict="Take it" if now >= TAKE else "Avoid it" if now <= AVOID else "Coin flip",
        spot=here,
        arrivals=tuple(
            Arrival(f.champion, f.side, share_of(f, here), _seconds_away(f, here))
            for f in standoff.fighters
        ),
        options=tuple(
            sorted((o for o in options if o.gain >= WORTH_SAYING), key=lambda o: -o.gain)
        ),
        ceiling=with_changes(best),
    )


def _seconds_away(fighter: Fighter, spot: tuple[float, float]) -> int:
    return round(max(0.0, math.dist((fighter.x, fighter.y), spot) - CLOSE) / SPEED)


def _towards_home(spot: tuple[float, float], side: Side) -> tuple[float, float]:
    """About ten seconds of walking back, without going past the base."""
    home = HOMES[side]
    distance = math.dist(spot, home)
    step = min(1.0, 0.2 / distance) if distance else 0.0
    return spot[0] + (home[0] - spot[0]) * step, spot[1] + (home[1] - spot[1]) * step
