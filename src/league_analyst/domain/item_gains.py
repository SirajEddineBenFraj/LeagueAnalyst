"""How much more often a champion wins with an item, next to others bought at the same point.

Teams that are ahead buy more items, so comparing "bought it" with "didn't" would praise every late
item. Here a second item only competes with other second items, bought in games that got that far.
"""

import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from league_analyst.domain.builds import Choice

FEWEST_GAMES = 60
SMALLEST_SHARE = 0.003
"""Of all games at this point. Rarer choices are usually mistakes or jokes."""
MOST_STEPS = 4


@dataclass(frozen=True)
class ItemGain:
    path: tuple[int, ...]
    """The items before it, and then the item itself."""
    games: int
    win_rate: float
    gain: float
    """Above or below the average of everyone who bought an item at this point."""
    error: float
    """Luck alone could explain a gain up to this size."""
    is_clear: bool


@dataclass(frozen=True)
class Step:
    """One point in the build: first item, second item, and so on."""

    number: int
    games: int
    win_rate: float
    items: tuple[ItemGain, ...]
    """The largest gain first."""


@dataclass(frozen=True)
class ItemGains:
    champion: str
    opponents: tuple[str, ...]
    """Whose matchups were added together."""
    singles: tuple[Step, ...]
    """Each item on its own, by when it was finished."""
    chains: tuple[Step, ...]
    """Items after the exact ones before them."""


def item_gains(
    champion: str,
    opponents: Sequence[str],
    singles: Mapping[int, Iterable[Choice]],
    chains: Mapping[int, Iterable[Choice]],
) -> ItemGains:
    return ItemGains(
        champion,
        tuple(opponents),
        tuple(_steps(singles)),
        tuple(_steps(chains)),
    )


def _steps(found: Mapping[int, Iterable[Choice]]) -> Iterable[Step]:
    for number in sorted(found):
        added: dict[tuple[int, ...], tuple[int, int]] = {}
        for choice in found[number]:
            games, won = added.get(choice.ids, (0, 0))
            added[choice.ids] = games + choice.games, won + choice.won
        total = sum(games for games, _ in added.values())
        if number > MOST_STEPS or total < FEWEST_GAMES:
            continue
        average = sum(won for _, won in added.values()) / total
        gains = [
            _gain(path, games, won, average)
            for path, (games, won) in added.items()
            if games >= max(FEWEST_GAMES, total * SMALLEST_SHARE)
        ]
        yield Step(number, total, average, tuple(sorted(gains, key=lambda gain: -gain.gain)))


def _gain(path: tuple[int, ...], games: int, won: int, average: float) -> ItemGain:
    rate = won / games
    error = 1.96 * math.sqrt(average * (1 - average) / games)
    return ItemGain(path, games, rate, rate - average, error, abs(rate - average) > error)
