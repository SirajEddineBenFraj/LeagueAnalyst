"""The part of the app that prepares for an opponent."""

import asyncio
from collections.abc import Iterable
from typing import Any

from pydantic import TypeAdapter
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.routing import Route

from league_analyst.application.scout_jungler import JunglerScout
from league_analyst.domain.draft import Role
from league_analyst.domain.pro_games import ProGame
from league_analyst.domain.scouting import (
    PlayerScout,
    Record,
    Risk,
    Target,
    TeamScout,
    find_risks,
    find_targets,
    matchup_table,
    scout,
)
from league_analyst.interface.answers import answer
from league_analyst.interface.jobs import Jobs
from league_analyst.interface.pro_api import summary
from league_analyst.interface.workspace import Workspace

LATEST_GAMES = 12

type Json = dict[str, Any]


class ScoutApi:
    def __init__(self, workspace: Workspace, jobs: Jobs) -> None:
        self._workspace = workspace
        self._jobs = jobs
        self._library = workspace.pro_library()
        self._junglers: dict[str, JunglerScout] = {}
        self._matchups: tuple[list[ProGame], dict[tuple[Role, str, str], Record]] | None = None

    @property
    def routes(self) -> list[Route]:
        return [
            Route("/api/scout/players", answer(self.players), methods=["POST"]),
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
        # Asked before the result. Work that ends in between would leave the page with half of it.
        done = job.done
        found = self._junglers.get(team)
        content = TypeAdapter(JunglerScout).dump_python(found, mode="json") if found else None
        return {"jungler": content, "done": done, "error": job.error}

    async def risks(self, request: Request) -> Json:
        """For each of my champions, the ones their player likes that beat it."""
        body = await request.json()
        found = await run_in_threadpool(self._scout, request.path_params["team"])
        return {"risks": await self._risks(found.players, body)}

    async def players(self, request: Request) -> Json:
        """The same for five Riot IDs, from their ranked games."""
        body = await request.json()
        names = [(Role(role), str(name)) for role, name in body["players"].items() if name]
        if wrong := [name for _, name in names if "#" not in name]:
            raise ValueError(
                f"A Riot ID has a # in it, like Name#EUW. This one doesn't: {wrong[0]}"
            )
        ranked, region = self._workspace.ranked_players(), str(body["region"])
        asked = [run_in_threadpool(ranked.scout, name, region, role) for role, name in names]
        answers = await asyncio.gather(*asked)
        found = [player for player in answers if player]
        missing = [name for (_, name), player in zip(names, answers, strict=True) if not player]
        return {
            "players": TypeAdapter(list[PlayerScout]).dump_python(found, mode="json"),
            "targets": TypeAdapter(tuple[Target, ...]).dump_python(
                find_targets(found), mode="json"
            ),
            "risks": await self._risks(found, body),
            "missing": missing,
        }

    async def _risks(self, players: Iterable[PlayerScout], body: Json) -> list[Json]:
        table = await run_in_threadpool(self._table)
        pools = {Role(role): [str(name) for name in names] for role, names in body["pools"].items()}
        risks = find_risks(players, pools, table)
        return list(TypeAdapter(list[Risk]).dump_python(risks, mode="json"))

    def _scout(self, team: str) -> TeamScout:
        found = scout(team, self._library.games())
        if found is None:
            raise ValueError(f"The library has no games of {team[:60]}")
        return found

    def _table(self) -> dict[tuple[Role, str, str], Record]:
        games = self._library.games()
        if self._matchups is None or self._matchups[0] is not games:
            self._matchups = games, matchup_table(games)
        return self._matchups[1]

    def _watch(self, team: str) -> None:
        library: list[ProGame] = self._library.games()
        for found in self._workspace.scout_jungler(library)(team):
            self._junglers[team] = found
