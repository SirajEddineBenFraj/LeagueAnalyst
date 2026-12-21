"""The part of the app that prepares for an opponent."""

from dataclasses import asdict
from typing import Any

from pydantic import TypeAdapter
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.routing import Route

from league_analyst.application.scout_jungler import JunglerScout
from league_analyst.domain.draft import Role
from league_analyst.domain.pro_games import ProGame
from league_analyst.domain.scouting import Record, TeamScout, matchup_table, scout
from league_analyst.interface.answers import answer
from league_analyst.interface.jobs import Jobs
from league_analyst.interface.pro_api import summary
from league_analyst.interface.workspace import Workspace

FEWEST_MEETINGS = 8
CLEARLY_WORSE = 0.45
LATEST_GAMES = 12

type Json = dict[str, Any]


class ScoutApi:
    def __init__(self, workspace: Workspace, jobs: Jobs) -> None:
        self._workspace = workspace
        self._jobs = jobs
        self._library = workspace.pro_library()
        self._junglers: dict[str, JunglerScout] = {}
        self._matchups: dict[tuple[Role, str, str], Record] | None = None

    @property
    def routes(self) -> list[Route]:
        return [
            Route("/api/scout/{team}", answer(self.scout)),
            Route("/api/scout/{team}/jungler", answer(self.jungler), methods=["POST"]),
            Route("/api/scout/{team}/risks", answer(self.risks), methods=["POST"]),
        ]

    async def scout(self, request: Request) -> Json:
        team = request.path_params["team"]
        found = await run_in_threadpool(self._scout, team)
        games = {game.game_id: game for game in self._library.games()}
        content = TypeAdapter(TeamScout).dump_python(found, mode="json")
        latest = [summary(games[name]) for name in found.game_ids[:LATEST_GAMES]]
        return {"scout": content, "latest": latest}

    async def jungler(self, request: Request) -> Json:
        """Ask again until it is done, because each game has to be collected."""
        team = request.path_params["team"]
        job = self._jobs.get(f"jungler {team}")
        if job is None or job.error:
            job = self._jobs.start(f"jungler {team}", lambda: self._watch(team))
        found = self._junglers.get(team)
        content = TypeAdapter(JunglerScout).dump_python(found, mode="json") if found else None
        return {"jungler": content, "done": job.done, "error": job.error}

    async def risks(self, request: Request) -> Json:
        """For each of my champions, the ones their player likes that beat it."""
        body = await request.json()
        found = await run_in_threadpool(self._scout, request.path_params["team"])
        table = await run_in_threadpool(self._table)
        risks = []
        for player in found.players:
            for mine in body["pools"].get(player.role, []):
                for pick in player.pool:
                    record = table.get((player.role, str(mine), pick.champion))
                    if record and record.games >= FEWEST_MEETINGS and record.rate <= CLEARLY_WORSE:
                        risks.append(
                            {
                                "role": player.role,
                                "mine": mine,
                                "theirs": pick.champion,
                                "player": player.name,
                                "played": pick.games,
                                "record": asdict(record),
                            }
                        )
        risks.sort(key=lambda risk: -risk["played"])
        return {"risks": risks}

    def _scout(self, team: str) -> TeamScout:
        found = scout(team, self._library.games())
        if found is None:
            raise ValueError(f"The library has no games of {team[:60]}")
        return found

    def _table(self) -> dict[tuple[Role, str, str], Record]:
        if self._matchups is None:
            self._matchups = matchup_table(self._library.games())
        return self._matchups

    def _watch(self, team: str) -> None:
        library: list[ProGame] = self._library.games()
        for found in self._workspace.scout_jungler(library)(team):
            self._junglers[team] = found
