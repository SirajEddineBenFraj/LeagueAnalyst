"""The part of the app about its own data: how new it is, how right it is, and updating it."""

import re
from collections.abc import Callable
from datetime import date
from typing import Any

from pydantic import TypeAdapter
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.routing import Route

from league_analyst.application.train import Knowledge
from league_analyst.domain.draft_habits import HabitQuality
from league_analyst.domain.logistic import ModelQuality
from league_analyst.interface.answers import answer
from league_analyst.interface.jobs import Jobs
from league_analyst.interface.updates import FIGHT_GAMES, learn_fights, update
from league_analyst.interface.workspace import Workspace

UPDATE = "update"
QUALITY = TypeAdapter(ModelQuality)

type Json = dict[str, Any]


class DataApi:
    def __init__(
        self,
        workspace: Workspace,
        jobs: Jobs,
        load_knowledge: Callable[[], Knowledge],
        forget: Callable[[], None],
    ) -> None:
        self._workspace = workspace
        self._jobs = jobs
        self._load_knowledge = load_knowledge
        self._forget = forget

    @property
    def routes(self) -> list[Route]:
        return [
            Route("/api/data", answer(self.data)),
            Route("/api/data", answer(self.update), methods=["POST"]),
            Route("/api/data/fights", answer(self.fights), methods=["POST"]),
            Route("/api/data/{name}", answer(self.add), methods=["PUT"]),
        ]

    async def data(self, request: Request) -> Json:
        return await run_in_threadpool(self._data)

    def _data(self) -> Json:
        job = self._jobs.get(UPDATE)
        found: Json = {
            "update": job and {"done": job.done, "error": job.error, "step": job.step},
            "ready": self._workspace.is_ready(),
            "years": sorted(file.stem for file in self._workspace.match_data.glob("*.csv")),
        }
        if not found["ready"]:
            return found
        knowledge = self._load_knowledge()
        fights = self._workspace.load_fights()
        return found | {
            "games": knowledge.history.games,
            "newest": knowledge.newest and f"{knowledge.newest:%Y-%m-%d}",
            "before": QUALITY.dump_python(knowledge.draft_quality, mode="json"),
            "during": QUALITY.dump_python(knowledge.win_quality, mode="json"),
            "fights": fights and QUALITY.dump_python(fights.knowledge.quality, mode="json"),
            "habits": TypeAdapter(HabitQuality).dump_python(knowledge.habit_quality),
        }

    async def update(self, request: Request) -> Json:
        """`games` is false when the newest match file was added by hand."""
        games = bool((await request.json()).get("games", True))
        self._jobs.start(UPDATE, lambda: self._update(games))
        return {"started": True}

    def _update(self, games: bool) -> Any:
        try:
            yield from update(self._workspace, date.today(), games=games)
        finally:
            self._forget()

    async def fights(self, request: Request) -> Json:
        self._jobs.start(UPDATE, lambda: learn_fights(self._workspace, FIGHT_GAMES))
        return {"started": True}

    async def add(self, request: Request) -> Json:
        """A match file somebody downloaded in the browser, because Google refused the app."""
        name = request.path_params["name"]
        year = re.match(r"(20\d\d)\D.*csv$", name.lower())
        if not year:
            raise ValueError("Add a match file from Oracle's Elixir. Its name begins with the year")
        folder = self._workspace.match_data
        folder.mkdir(parents=True, exist_ok=True)
        unfinished = folder / f"{year[1]}.csv.part"
        start = b""
        with unfinished.open("wb") as file:
            async for piece in request.stream():
                start = start or piece[:200]
                file.write(piece)
        if b"gameid" not in start:
            unfinished.unlink()
            raise ValueError("This is not a match file from Oracle's Elixir")
        unfinished.replace(folder / f"{year[1]}.csv")
        return {"year": int(year[1])}
