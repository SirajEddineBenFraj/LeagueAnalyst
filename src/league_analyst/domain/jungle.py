"""Reads a jungler's first minutes: the clear, and the reasons behind each move after it."""

import math
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from statistics import mean

from league_analyst.domain.draft import Role, Side
from league_analyst.domain.events import join

CS_PER_CAMP = 4
LATE_LEVEL_TWO = 92
FULL_CLEAR = 6
WEAK_HEALTH = 0.6
# Where each camp is, from the top left corner of the map. Blue's jungle first, then red's.
CAMPS = {
    "blue side Blue buff": (0.258, 0.469),
    "blue side Gromp": (0.142, 0.432),
    "blue side Wolves": (0.255, 0.564),
    "blue side Raptors": (0.460, 0.630),
    "blue side Red buff": (0.524, 0.730),
    "blue side Krugs": (0.572, 0.818),
    "red side Blue buff": (0.744, 0.529),
    "red side Gromp": (0.857, 0.567),
    "red side Wolves": (0.743, 0.436),
    "red side Raptors": (0.539, 0.364),
    "red side Red buff": (0.479, 0.268),
    "red side Krugs": (0.426, 0.184),
    "top Scuttle Crab": (0.297, 0.355),
    "bottom Scuttle Crab": (0.709, 0.653),
}
FARTHEST_FROM_CAMP = 0.12
BUFF_OF = {
    "Blue buff": "Blue buff",
    "Gromp": "Blue buff",
    "Wolves": "Blue buff",
    "Red buff": "Red buff",
    "Krugs": "Red buff",
    "Raptors": "Red buff",
}
LANES = {Role.TOP: "top", Role.MID: "mid", Role.BOT: "bot", Role.SUPPORT: "bot"}


@dataclass(frozen=True)
class ClearStep:
    clock: int
    place: str | None
    """The nearest camp, or None when they were nowhere near one."""
    x: float
    y: float
    camps: int
    """Camps taken so far."""
    level: int


@dataclass(frozen=True)
class LanerState:
    champion: str
    role: Role
    side: Side
    level: int
    health: float | None
    """None when the last reading is too old to mean anything."""
    x: float
    y: float

    @property
    def pushed_up(self) -> bool:
        """Past the middle of the map, on the enemy's half."""
        towards_red = (self.x + 1 - self.y) / 2
        return towards_red > 0.54 if self.side is Side.BLUE else towards_red < 0.46


@dataclass(frozen=True)
class Move:
    """Something the jungler did after the clear."""

    clock: int
    what: str
    place: str
    success: bool
    reasons: tuple[str, ...]
    lane: Role | None = None
    """The lane that was ganked."""


@dataclass(frozen=True)
class JungleGame:
    champion: str
    player: str
    side: Side
    won: bool
    levels: dict[int, int]
    clear: tuple[ClearStep, ...]
    moves: tuple[Move, ...]

    @property
    def first_gank(self) -> Move | None:
        return next((move for move in self.moves if move.lane), None)

    @property
    def clear_ends(self) -> int:
        """Camps appeared 35 seconds later before 2026, so those clears get another minute."""
        return 180 if self.levels.get(2, 0) < LATE_LEVEL_TWO else 240

    @property
    def camps_cleared(self) -> int | None:
        return next((step.camps for step in self.clear if step.clock >= self.clear_ends), None)


@dataclass(frozen=True)
class ClearStudy:
    """How a champion's first clear usually goes."""

    games: int
    starts: dict[str, int]
    """Which buff they began next to, and how often."""
    camps: float
    """By the end of the first clear."""
    level_four: float | None
    """Seconds, on average."""
    first_gank: float | None
    lanes: dict[Role, int]
    """Where the first gank went, and how often."""


def nearest_camp(x: float, y: float) -> str | None:
    name = min(CAMPS, key=lambda camp: math.dist((x, y), CAMPS[camp]))
    return name if math.dist((x, y), CAMPS[name]) <= FARTHEST_FROM_CAMP else None


def is_top_half(x: float, y: float) -> bool:
    return y < 1 - x


def lane_at(x: float, y: float) -> Role | None:
    """The lane a spot is in. None in the jungle, the river and the bases."""
    if (x < 0.2 and y > 0.8) or (x > 0.8 and y < 0.2):
        return None
    if x < 0.15 or y < 0.15:
        return Role.TOP
    if x > 0.85 or y > 0.85:
        return Role.BOT
    return Role.MID if abs(x + y - 1) < 0.1 and 0.25 < x < 0.75 else None


def explain_gank(
    victim: LanerState, ally: LanerState | None, my_level: int, helpers: Mapping[str, Role]
) -> tuple[str, ...]:
    """Lists what made this kill possible, from what the data shows and nothing else."""
    reasons = []
    if victim.pushed_up:
        reasons.append(f"{victim.champion} was past the middle of the lane, far from a tower")
    if my_level > victim.level:
        reasons.append(f"it was level {my_level} against level {victim.level}")
    if victim.health is not None and victim.health < WEAK_HEALTH:
        reasons.append(f"{victim.champion} was already down to {victim.health:.0%} health")
    if ally and ally.health and victim.health and ally.health - victim.health > 0.25:
        reasons.append(f"{ally.champion} had won the trade before it")
    if others := [n for n, role in helpers.items() if LANES.get(role) != LANES.get(victim.role)]:
        reasons.append(f"{join(others)} came along")
    return tuple(reasons)


def explain_clear(game: JungleGame) -> tuple[str, ...]:
    """Links the order of the clear to what came after it."""
    reasons = []
    minute = f"{game.clear_ends // 60}:00"
    if (camps := game.camps_cleared) is not None:
        reasons.append(
            f"A full clear: {camps} camps by {minute}"
            if camps >= FULL_CLEAR
            else f"Only {camps} camps by {minute}, which left time to act earlier"
        )
    start = game.clear[0].place if game.clear else None
    gank = game.first_gank
    if start and gank and gank.lane is not Role.MID:
        began_top = is_top_half(*CAMPS[start])
        ganked_top = gank.lane is Role.TOP
        lane = "top" if ganked_top else "bottom"
        if began_top != ganked_top:
            reasons.append(f"Started on the other side, so the clear ended near {lane} for a gank")
        else:
            reasons.append(f"Came back to the {lane} side, where the clear began, for a gank")
    return tuple(reasons)


def study_clears(games: Sequence[JungleGame]) -> ClearStudy | None:
    if not games:
        return None
    starts = Counter(
        BUFF_OF[place.split("side ")[1]]
        for game in games
        if game.clear and (place := game.clear[0].place) and "side " in place
    )
    ganks = [gank for game in games if (gank := game.first_gank)]
    camps = [cleared for game in games if (cleared := game.camps_cleared) is not None]
    fours = [game.levels[4] for game in games if 4 in game.levels]
    return ClearStudy(
        games=len(games),
        starts=dict(starts.most_common()),
        camps=mean(camps) if camps else 0,
        level_four=mean(fours) if fours else None,
        first_gank=mean(gank.clock for gank in ganks) if ganks else None,
        lanes=dict(Counter(gank.lane for gank in ganks if gank.lane).most_common()),
    )
