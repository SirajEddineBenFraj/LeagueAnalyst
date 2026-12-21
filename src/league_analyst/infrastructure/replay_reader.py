"""Combines a replay file with Riot's timeline of the same match."""

from dataclasses import replace
from pathlib import Path

from league_analyst.application.report import Recording
from league_analyst.domain.draft import Draft, Side, TeamDraft
from league_analyst.infrastructure.champions import ChampionCatalog
from league_analyst.infrastructure.riot_api import RiotApiError, RiotMatches
from league_analyst.infrastructure.riot_timeline import read_timeline
from league_analyst.infrastructure.rofl import read_replay

NO_KEY = (
    "This replay shows the draft and final numbers only. Add a Riot API key to see the map, "
    "turning points and decisions."
)
NO_ID = (
    "This file has lost its match ID, so only the draft and final numbers are shown. Give it its "
    "original name back, such as EUW1-7997700461.rofl."
)


class RoflReader:
    def __init__(self, matches: RiotMatches, catalog: ChampionCatalog) -> None:
        self._matches = matches
        self._catalog = catalog

    def read(self, replay: Path) -> Recording:
        file = read_replay(replay)
        results = tuple(
            replace(p, champion=self._catalog.display_name(p.champion) or p.champion)
            for p in file.players
        )
        draft = Draft(
            *(
                TeamDraft(
                    f"{side.title()} team",
                    {p.role: p.champion for p in results if p.side is side},
                    {p.role: p.name for p in results if p.side is side},
                )
                for side in Side
            )
        )
        recording = Recording(draft, results=results, note=None if file.match_id else NO_ID)
        if not file.match_id:
            return recording
        try:
            found = self._matches.fetch(file.match_id)
        except RiotApiError as error:
            return replace(recording, note=f"{error}. Showing the draft and final numbers only.")
        if found is None:
            return replace(recording, note=NO_KEY)
        match, timeline = found
        snapshots, events = read_timeline(match, timeline, self._catalog.display_name)
        bans = {
            Side.BLUE if team["teamId"] == 100 else Side.RED: tuple(
                name
                for ban in team["bans"]
                if (name := self._catalog.name_of_number(ban["championId"]))
            )
            for team in match["info"]["teams"]
        }
        return replace(recording, timeline=snapshots, events=events, bans=bans)
