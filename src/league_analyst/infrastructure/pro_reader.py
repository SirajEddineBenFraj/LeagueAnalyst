"""Combines a professional game with Riot's timeline and the broadcast."""

from typing import Any

from league_analyst.application.report import Recording
from league_analyst.domain.draft import Side
from league_analyst.domain.players import PlayerResult, Stat
from league_analyst.domain.pro_games import ProGame
from league_analyst.domain.vod import Vod, find_vod
from league_analyst.infrastructure.champions import ChampionCatalog
from league_analyst.infrastructure.leaguepedia import Leaguepedia
from league_analyst.infrastructure.riot_timeline import read_pauses, read_timeline

NO_DATA = (
    "Riot shares no timeline for this game, so there is no map. LPL games, for example, are "
    "never shared."
)
NO_VIDEO = "Leaguepedia has no broadcast link for this game yet."


class LeaguepediaReader:
    def __init__(self, wiki: Leaguepedia, catalog: ChampionCatalog) -> None:
        self._wiki = wiki
        self._catalog = catalog

    def read(self, game: ProGame) -> Recording:
        found = self._wiki.match(game.game_id)
        links = self._wiki.videos(game.game_id).get(game.game_id, {})
        pauses = read_pauses(found[1]) if found else ()
        vod = find_vod(links.get("VodPB"), links.get("VodGameStart"), links.get("Vod"), pauses)
        notes = [note for note, missing in ((NO_DATA, not found), (NO_VIDEO, not vod)) if missing]
        base = Recording(game.draft, bans=game.bans, vod=vod, note=" ".join(notes) or None)
        if not found:
            return base
        return self._with_timeline(base, game, *found, vod)

    def _with_timeline(
        self, base: Recording, game: ProGame, match: Any, timeline: Any, vod: Vod | None
    ) -> Recording:
        second = vod.second_of if vod else float
        snapshots, events = read_timeline(match, timeline, self._catalog.display_name, second)
        return Recording(
            draft=base.draft,
            timeline=snapshots,
            events=events,
            results=self._results(game, match["info"]),
            bans=base.bans,
            vod=vod,
            note=base.note,
        )

    def _results(self, game: ProGame, info: Any) -> tuple[PlayerResult, ...]:
        """Riot doesn't know roles in tournament games, so those come from the draft."""
        minutes = info["gameDuration"] / 60
        numbers = {
            self._catalog.display_name(p["championName"]) or p["championName"]: p
            for p in info["participants"]
        }
        results = []
        for side in Side:
            team = game.draft.side(side)
            for role, champion in team.picks.items():
                if (player := numbers.get(champion)) is None:
                    continue
                minions = player["totalMinionsKilled"] + player["neutralMinionsKilled"]
                results.append(
                    PlayerResult(
                        name=team.players.get(role, champion),
                        side=side,
                        role=role,
                        champion=champion,
                        won=side is game.winner,
                        kills=player["kills"],
                        deaths=player["deaths"],
                        assists=player["assists"],
                        per_minute={
                            Stat.CS: minions / minutes,
                            Stat.GOLD: player["goldEarned"] / minutes,
                            Stat.DAMAGE: player["totalDamageDealtToChampions"] / minutes,
                            Stat.VISION: player["visionScore"] / minutes,
                            Stat.DEATHS: player["deaths"] / minutes,
                        },
                    )
                )
        return tuple(results)
