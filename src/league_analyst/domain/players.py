"""How each player did, and how that compares with professionals in the same role."""

from bisect import bisect_left
from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from league_analyst.domain.draft import Role, Side


class Stat(StrEnum):
    """All per minute, so games of different lengths can be compared."""

    CS = "cs"
    GOLD = "gold"
    DAMAGE = "damage"
    VISION = "vision"
    DEATHS = "deaths"


@dataclass(frozen=True)
class PlayerResult:
    name: str
    side: Side
    role: Role
    champion: str
    won: bool
    kills: int
    deaths: int
    assists: int
    per_minute: dict[Stat, float]


@dataclass(frozen=True)
class Comparison:
    stat: Stat
    value: float
    typical: float
    """What the median professional in this role does."""
    percentile: float
    """0 is worse than every professional, and 1 is better than all of them."""


@dataclass(frozen=True)
class Benchmarks:
    """For each role and stat, evenly spaced quantiles of professional games, from low to high."""

    quantiles: dict[Role, dict[Stat, tuple[float, ...]]]

    def compare(self, player: PlayerResult) -> tuple[Comparison, ...]:
        """Weakest first, because that is where there is most to gain."""
        comparisons = []
        for stat, levels in self.quantiles.get(player.role, {}).items():
            value = player.per_minute[stat]
            share = _share_below(levels, value)
            comparisons.append(
                Comparison(
                    stat,
                    value,
                    typical=levels[len(levels) // 2],
                    percentile=1 - share if stat is Stat.DEATHS else share,
                )
            )
        return tuple(sorted(comparisons, key=lambda c: c.percentile))


def _share_below(levels: tuple[float, ...], value: float) -> float:
    above = bisect_left(levels, value)
    if above == 0:
        return 0.0
    if above == len(levels):
        return 1.0
    low, high = levels[above - 1], levels[above]
    return (above - 1 + (value - low) / (high - low)) / (len(levels) - 1)


@dataclass(frozen=True)
class Death:
    clock: int
    video_second: float
    place: str
    alone: bool
    cost: float
    """How much this team's win chance fell from the gold it gave away."""


@dataclass(frozen=True)
class PlayerReport:
    result: PlayerResult
    comparisons: tuple[Comparison, ...] = ()
    deaths: tuple[Death, ...] = ()
    """Costliest first."""
    impact: float | None = None
    """Win chance added by kills and assists, minus what deaths cost. None without a timeline."""
    advice: tuple[str, ...] = ()
    """What to work on first."""


WEAK = 0.25
ADVICE = {
    Stat.CS: "{value:.1f} CS a minute, where professionals get {typical:.1f}. Catch side waves "
    "between fights instead of waiting in mid.",
    Stat.GOLD: "{value:.0f} gold a minute, where professionals get {typical:.0f}. Every minute "
    "without a wave or camp widens that gap.",
    Stat.DAMAGE: "{value:.0f} damage a minute, where professionals deal {typical:.0f}. Join fights "
    "earlier, and hit whoever is in range before going for the perfect target.",
    Stat.VISION: "{value:.1f} vision score a minute, where professionals get {typical:.1f}. Buy a "
    "control ward on every back and use your trinket whenever it is up.",
    Stat.DEATHS: "One death every {every:.0f} minutes. Professionals in this role die every "
    "{typical_every:.0f}.",
}


JUNGLE_CS = (
    "{value:.1f} CS a minute, where professionals get {typical:.1f}. Plan the next two camps "
    "before you leave a lane, and drop a gank that isn't there yet."
)


def advise(
    role: Role, comparisons: Sequence[Comparison], deaths: Sequence[Death]
) -> tuple[str, ...]:
    texts = ADVICE | ({Stat.CS: JUNGLE_CS} if role is Role.JUNGLE else {})
    tips = [
        texts[c.stat].format(
            value=c.value,
            typical=c.typical,
            every=1 / max(c.value, 0.01),
            typical_every=1 / max(c.typical, 0.01),
        )
        for c in comparisons
        if c.percentile < WEAK
    ][:2]
    alone = sum(death.alone for death in deaths)
    if alone >= 2 and alone >= len(deaths) / 3:
        tips.insert(
            0,
            f"{alone} of {len(deaths)} deaths came with no teammate near. Before you walk "
            "somewhere dark, check who could reach you.",
        )
    return tuple(tips)
