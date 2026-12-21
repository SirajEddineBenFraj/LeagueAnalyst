"""Finished professional games, and how to find the ones that look like a given draft."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from datetime import datetime

from league_analyst.domain.draft import Draft, Role, Side, TeamDraft

SAME_ROLE = 1.0
OTHER_ROLE = 0.5
# A game against the same enemies teaches almost as much as one with the same team.
ENEMY_SHARE = 0.8


@dataclass(frozen=True)
class LaneLead:
    """Blue minus red, at 10 and at 15 minutes."""

    gold: tuple[int, int]
    cs: tuple[int, int]
    xp: tuple[int, int]


@dataclass(frozen=True)
class ProGame:
    game_id: str
    played_at: datetime
    league: str
    patch: str
    number: int
    """Which game of the series this was."""
    draft: Draft
    bans: Mapping[Side, tuple[str, ...]]
    winner: Side
    seconds: int
    kills: Mapping[Side, int]
    lanes: Mapping[Role, LaneLead] = field(default_factory=dict)
    """Empty when the source has no numbers for the early game."""
    pick_order: Mapping[Side, tuple[str, ...]] = field(default_factory=dict)
    firsts: Mapping[str, Side] = field(default_factory=dict)
    """Who got the first dragon, herald, tower and baron. Leaves out what nobody recorded."""

    @property
    def has_timeline(self) -> bool:
        """Riot shares timelines for games on its tournament servers. LPL games are not on them."""
        return self.game_id.startswith("LOLTMNT")


@dataclass(frozen=True)
class SimilarGame:
    game: ProGame
    side: Side
    """The team in that game that plays like yours."""
    score: float
    allies: tuple[str, ...]
    enemies: tuple[str, ...]

    @property
    def won(self) -> bool:
        return self.game.winner is self.side


def find_similar(
    games: Iterable[ProGame], mine: TeamDraft, theirs: TeamDraft, count: int = 12
) -> list[SimilarGame]:
    """Looks at every game from both sides. Unfinished drafts work too."""
    found = []
    for game in games:
        for side in Side:
            ours, ally_score = _overlap(mine, game.draft.side(side))
            enemies, enemy_score = _overlap(theirs, game.draft.side(side.opponent))
            score = ally_score + ENEMY_SHARE * enemy_score
            if score > SAME_ROLE:
                found.append(SimilarGame(game, side, score, ours, enemies))
    found.sort(key=lambda similar: (similar.score, similar.game.played_at), reverse=True)
    return found[:count]


def _overlap(wanted: TeamDraft, played: TeamDraft) -> tuple[tuple[str, ...], float]:
    roles: dict[str, Role] = {champion: role for role, champion in played.picks.items()}
    shared = [(role, champion) for role, champion in wanted.picks.items() if champion in roles]
    score = sum(SAME_ROLE if roles[c] is role else OTHER_ROLE for role, c in shared)
    return tuple(champion for _, champion in shared), score


def search(games: Iterable[ProGame], words: str, limit: int) -> list[ProGame]:
    """Every word has to match a team, player, champion or league. Newest first."""
    wanted = [word for word in words.casefold().split() if word]
    found = [game for game in games if all(word in _text(game) for word in wanted)]
    found.sort(key=lambda game: game.played_at, reverse=True)
    return found[:limit]


def _text(game: ProGame) -> str:
    parts = [game.league]
    for side in Side:
        team = game.draft.side(side)
        parts += [team.team, *team.picks.values(), *team.players.values()]
    return " ".join(parts).casefold()
