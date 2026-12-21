"""The parts of the app about professional games: the library, reviews, and matchups."""

from collections.abc import Callable
from typing import Any

from pydantic import TypeAdapter
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.routing import Route

from league_analyst.application.study_matchup import Matchup
from league_analyst.application.train import Knowledge
from league_analyst.domain.draft import Role, Side, TeamDraft
from league_analyst.domain.engagement import Engagement, Standoff, assess
from league_analyst.domain.pro_games import ProGame, SimilarGame, find_similar, search
from league_analyst.infrastructure.pro_library import ProLibrary
from league_analyst.interface.answers import answer
from league_analyst.interface.jobs import Jobs
from league_analyst.interface.workspace import Workspace

MOST_GAMES = 60

type Json = dict[str, Any]


class ProApi:
    def __init__(
        self, workspace: Workspace, jobs: Jobs, load_knowledge: Callable[[], Knowledge]
    ) -> None:
        self._workspace = workspace
        self._jobs = jobs
        self._load_knowledge = load_knowledge
        self._library: ProLibrary = workspace.pro_library()
        self._matchups: dict[tuple[Role, str, str], Matchup] = {}

    @property
    def routes(self) -> list[Route]:
        return [
            Route("/api/pro", answer(self.games)),
            Route("/api/pro/similar", answer(self.similar), methods=["POST"]),
            Route("/api/pro/{game}", answer(self.review), methods=["POST"]),
            Route("/api/matchups", answer(self.matchup), methods=["POST"]),
            Route("/api/fight", answer(self.fight), methods=["POST"]),
        ]

    async def games(self, request: Request) -> Json:
        words = request.query_params.get("search", "")
        games = await run_in_threadpool(self._games)
        found = await run_in_threadpool(search, games, words, MOST_GAMES)
        return {"games": [summary(game) for game in found], "total": len(games)}

    async def similar(self, request: Request) -> Json:
        body = await request.json()
        mine, theirs = (
            TeamDraft(side, {Role(role): str(c) for role, c in body[side].items() if c})
            for side in ("mine", "theirs")
        )
        games = await run_in_threadpool(self._games)
        found = await run_in_threadpool(find_similar, games, mine, theirs)
        return {"games": [_similar(entry) for entry in found]}

    async def review(self, request: Request) -> Json:
        """The first time, this asks Leaguepedia, which can take a while."""
        games = await run_in_threadpool(self._games)
        name = request.path_params["game"]
        game = next((game for game in games if game.game_id == name), None)
        if game is None:
            raise ValueError("This game is not in the library")
        if self._workspace.report_file(name).is_file() and not await self._is_old(name):
            return {"game": name, "done": True}
        self._jobs.start(name, lambda: self._review(game))
        return {"game": name, "done": False}

    async def matchup(self, request: Request) -> Json:
        """Ask again until it is done. Every answer has a few more games in it."""
        body = await request.json()
        role, me, them = Role(body["role"]), str(body["me"]), str(body["them"])
        await run_in_threadpool(self._games)
        name = f"matchup {role} {me} {them}"
        job = self._jobs.get(name)
        if job is None or (job.error and body.get("again")):
            job = self._jobs.start(name, lambda: self._study(role, me, them))
        found = self._matchups.get((role, me, them))
        content = TypeAdapter(Matchup).dump_python(found, mode="json") if found else None
        return {
            "matchup": content,
            "done": job.done,
            "error": job.error,
            "hasKey": self._workspace.has_riot_key(),
        }

    async def fight(self, request: Request) -> Json:
        """Judges a fight somebody drew on the map."""
        knowledge = await run_in_threadpool(self._workspace.load_fights)
        if knowledge is None:
            raise FileNotFoundError("Run `league-analyst learn-fights` first")
        body = await request.json()
        standoff = TypeAdapter(Standoff).validate_python(body["standoff"])
        found = assess(Side(body["side"]), standoff, knowledge.model)
        return {
            "engagement": TypeAdapter(Engagement | None).dump_python(found, mode="json"),
            "accuracy": knowledge.quality.accuracy,
            "fights": knowledge.quality.games,
        }

    def _games(self) -> list[ProGame]:
        games = self._library.games()
        if not games:
            raise FileNotFoundError("Run `league-analyst train` to fill the library")
        return games

    async def _is_old(self, name: str) -> bool:
        """True for a report another version of the app wrote."""
        try:
            await run_in_threadpool(self._workspace.report(name).load)
        except ValueError:
            return True
        return False

    def _review(self, game: ProGame) -> None:
        report = self._workspace.review_pro(self._load_knowledge())(game)
        self._workspace.report(game.game_id).save(report)

    def _study(self, role: Role, me: str, them: str) -> None:
        for result in self._workspace.study_matchup(self._games())(role, me, them):
            self._matchups[role, me, them] = result


def summary(game: ProGame) -> Json:
    return {
        "id": game.game_id,
        "playedAt": f"{game.played_at:%Y-%m-%d}",
        "league": game.league,
        "patch": game.patch,
        "number": game.number,
        "winner": game.winner,
        "minutes": round(game.seconds / 60),
        "hasTimeline": game.has_timeline,
        "teams": {
            side: {
                "name": game.draft.side(side).team,
                "picks": game.draft.side(side).picks,
                "bans": game.bans[side],
                "kills": game.kills[side],
            }
            for side in Side
        },
    }


def _similar(entry: SimilarGame) -> Json:
    return {
        **summary(entry.game),
        "side": entry.side,
        "won": entry.won,
        "allies": entry.allies,
        "enemies": entry.enemies,
    }
