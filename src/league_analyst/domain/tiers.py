"""Tier lists from professional games."""

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import timedelta
from enum import StrEnum

from league_analyst.domain.draft import Role, Side
from league_analyst.domain.pro_games import ProGame

RECENT = timedelta(days=90)
STEADYING_GAMES = 100
"""Every record starts with this many even games, so a lucky week doesn't reach the top."""
FEWEST_GAMES = 10
DUOS = ((Role.BOT, Role.SUPPORT), (Role.JUNGLE, Role.MID), (Role.TOP, Role.JUNGLE))


class Tier(StrEnum):
    S = "S"
    A = "A"
    B = "B"
    C = "C"
    D = "D"


PRESENCE = {Tier.S: 0.45, Tier.A: 0.25, Tier.B: 0.12, Tier.C: 0.05}
STRENGTH = {Tier.S: 0.55, Tier.A: 0.525, Tier.B: 0.495, Tier.C: 0.47}


@dataclass(frozen=True)
class Ranked:
    names: tuple[str, ...]
    """One champion or item, or two champions."""
    role: Role | None
    games: int
    won: int
    tier: Tier
    presence: float | None = None
    """The share of games it was picked or banned in."""
    partner_role: Role | None = None


def recent(games: Sequence[ProGame]) -> list[ProGame]:
    newest = max((game.played_at for game in games), default=None)
    return [game for game in games if newest and game.played_at >= newest - RECENT]


def rank_champions(games: Sequence[ProGame]) -> list[Ranked]:
    """By how often teams fight over a champion, which says more than its win rate."""
    played: Counter[tuple[str, Role]] = Counter()
    won: Counter[tuple[str, Role]] = Counter()
    banned: Counter[str] = Counter()
    for game in games:
        banned.update({champion for bans in game.bans.values() for champion in bans})
        for side in Side:
            for role, champion in game.draft.side(side).picks.items():
                played[champion, role] += 1
                won[champion, role] += game.winner is side
    main = {}
    for (champion, role), _ in reversed(played.most_common()):
        main[champion] = role
    found = []
    for (champion, role), count in played.items():
        bans = banned[champion] if main[champion] is role else 0
        presence = (count + bans) / len(games)
        if count >= FEWEST_GAMES:
            tier = _tier(presence, PRESENCE)
            found.append(
                Ranked((champion,), role, count, won[champion, role], tier, min(presence, 1))
            )
    return sorted(found, key=lambda entry: -(entry.presence or 0))


def rank_duos(games: Sequence[ProGame]) -> list[Ranked]:
    played: Counter[tuple[tuple[str, str], Role, Role]] = Counter()
    won: Counter[tuple[tuple[str, str], Role, Role]] = Counter()
    for game in games:
        for side in Side:
            picks = game.draft.side(side).picks
            for first, second in DUOS:
                duo = (picks[first], picks[second]), first, second
                played[duo] += 1
                won[duo] += game.winner is side
    found = [
        Ranked(duo[0], duo[1], count, won[duo], _strength(count, won[duo]), partner_role=duo[2])
        for duo, count in played.items()
        if count >= FEWEST_GAMES
    ]
    return sorted(found, key=lambda entry: -steady_rate(entry.games, entry.won))


def rank_items(purchases: Iterable[tuple[str, Role, bool]]) -> list[Ranked]:
    """Takes every finished item, who bought it, and whether they won."""
    played: Counter[tuple[str, Role]] = Counter()
    won: Counter[tuple[str, Role]] = Counter()
    for name, role, win in purchases:
        played[name, role] += 1
        won[name, role] += win
    found = [
        Ranked((name,), role, count, won[name, role], _strength(count, won[name, role]))
        for (name, role), count in played.items()
        if count >= FEWEST_GAMES
    ]
    return sorted(found, key=lambda entry: -steady_rate(entry.games, entry.won))


def steady_rate(games: int, won: int) -> float:
    return (won + STEADYING_GAMES / 2) / (games + STEADYING_GAMES)


def _strength(games: int, won: int) -> Tier:
    return _tier(steady_rate(games, won), STRENGTH)


def _tier(value: float, limits: dict[Tier, float]) -> Tier:
    return next((tier for tier, least in limits.items() if value >= least), Tier.D)
