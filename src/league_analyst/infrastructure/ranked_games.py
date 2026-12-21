"""Looks through the ranked games of a champion's best players for one matchup."""

from collections.abc import Iterator
from datetime import UTC, datetime
from typing import Any

from league_analyst.domain.draft import Draft, Role, Side, TeamDraft
from league_analyst.domain.pro_games import ProGame
from league_analyst.infrastructure.champions import ChampionCatalog
from league_analyst.infrastructure.opgg import OpGg
from league_analyst.infrastructure.riot_api import RiotMatches

PLAYERS = 6
GAMES_PER_PLAYER = 20
"""Together, about the most a personal Riot key allows in two minutes."""
POSITIONS = dict(zip(("TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY"), Role, strict=True))


class ChallengerGames:
    def __init__(self, opgg: OpGg, riot: RiotMatches, catalog: ChampionCatalog) -> None:
        self._opgg = opgg
        self._riot = riot
        self._catalog = catalog

    def find(self, role: Role, me: str, them: str) -> Iterator[ProGame]:
        if not self._riot.has_key:
            return
        for name, tag in self._opgg.best_players(me)[:PLAYERS]:
            for match_id in self._riot.recent(name, tag, "KR", GAMES_PER_PLAYER):
                game = self._read(match_id, self._riot.summary(match_id)["info"])
                if game and _has(game, role, me, them):
                    yield game

    def _read(self, match_id: str, info: dict[str, Any]) -> ProGame | None:
        teams: dict[Side, TeamDraft] = {}
        for side, number in ((Side.BLUE, 100), (Side.RED, 200)):
            players = [p for p in info["participants"] if p["teamId"] == number]
            roles = [POSITIONS.get(player.get("teamPosition", "")) for player in players]
            if set(roles) != set(Role):
                return None
            named = {
                role: (self._catalog.display_name(p["championName"]) or p["championName"], p)
                for role, p in zip(roles, players, strict=True)
                if role
            }
            teams[side] = TeamDraft(
                f"{side} side".capitalize(),
                {role: champion for role, (champion, _) in named.items()},
                {role: str(p.get("riotIdGameName", "")) for role, (_, p) in named.items()},
            )
        won = {team["teamId"]: team["win"] for team in info["teams"]}
        return ProGame(
            game_id=match_id,
            played_at=datetime.fromtimestamp(info["gameCreation"] / 1000, UTC).replace(tzinfo=None),
            league="Challenger",
            patch=".".join(info["gameVersion"].split(".")[:2]),
            number=1,
            draft=Draft(teams[Side.BLUE], teams[Side.RED]),
            bans=dict.fromkeys(Side, ()),
            winner=Side.BLUE if won[100] else Side.RED,
            seconds=info["gameDuration"],
            kills=dict.fromkeys(Side, 0),
        )


def _has(game: ProGame, role: Role, me: str, them: str) -> bool:
    return {game.draft.side(side).picks[role] for side in Side} == {me, them}
