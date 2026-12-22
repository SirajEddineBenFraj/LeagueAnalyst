"""The app's web server. It only answers this computer."""

import re
import threading
from collections.abc import Callable
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.middleware import Middleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, Response
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from league_analyst.application.report import REPORT_FORMAT
from league_analyst.application.review_vod import ReviewRequest
from league_analyst.application.train import Knowledge
from league_analyst.domain.draft import Role, Side
from league_analyst.domain.draft_room import DraftRoom, DraftView, Teams
from league_analyst.domain.prep import Play, Prep, Squad
from league_analyst.domain.series import Series
from league_analyst.domain.tier_list import TierList
from league_analyst.infrastructure.league_client import ReplayPlayer, installed_patch
from league_analyst.infrastructure.replay_library import ReplayLibrary, SavedReplay
from league_analyst.infrastructure.rofl import read_patch
from league_analyst.interface.answers import PAGES, Pages, answer
from league_analyst.interface.builds_api import BuildsApi
from league_analyst.interface.data_api import DataApi
from league_analyst.interface.fights_api import FightsApi
from league_analyst.interface.jobs import Jobs
from league_analyst.interface.pro_api import ProApi
from league_analyst.interface.saved_api import SavedApi
from league_analyst.interface.scout_api import ScoutApi
from league_analyst.interface.series_api import InvitesApi, RoomsApi, show_series
from league_analyst.interface.videos_api import VideosApi
from league_analyst.interface.workspace import Workspace

VIDEOS = {".mp4", ".mkv", ".webm", ".mov", ".avi"}

type Json = dict[str, Any]


class App:
    def __init__(self, workspace: Workspace, replay_folders: tuple[Path, ...]) -> None:
        self._workspace = workspace
        self._folders = (*replay_folders, workspace.uploads)
        self._jobs = Jobs()
        self._pro = ProApi(workspace, self._jobs, self._load_knowledge)
        self._one_video_at_a_time = threading.Lock()
        self._library: ReplayLibrary | None = None
        self._knowledge: tuple[float, Knowledge] | None = None

    def build(self) -> Starlette:
        files = self._workspace
        rooms = RoomsApi(lambda: self._workspace.catalog().names)
        icons = StaticFiles(directory=self._workspace.champions, check_dir=False)
        return Starlette(
            routes=[
                Route("/api/state", answer(self.state)),
                Route("/api/draft", answer(self.draft), methods=["POST"]),
                Route("/api/games/{name}", self.game),
                Route("/api/games/{name}", answer(self.review), methods=["POST"]),
                Route("/api/uploads/{name}", answer(self.upload), methods=["PUT"]),
                Route("/api/jobs/{name}", answer(self.job)),
                Route("/video/{name}", self.video),
                *self._pro.routes,
                *BuildsApi(self._workspace).routes,
                *DataApi(files, self._jobs, self._load_knowledge, self._forget).routes,
                *FightsApi(self._workspace).routes,
                *SavedApi("plans", Series, self._workspace.plans(), show_series).routes,
                *SavedApi("tierlists", TierList, files.tier_lists(), _show(TierList)).routes,
                *SavedApi("preps", Prep, files.preps(), _show(Prep)).routes,
                *SavedApi("squads", Squad, files.squads(), _show(Squad)).routes,
                *SavedApi("plays", Play, files.plays(), _show(Play)).routes,
                *ScoutApi(files, self._jobs).routes,
                Route("/api/league/{name}", answer(self.watch_in_league), methods=["POST"]),
                *VideosApi(self._workspace).routes,
                *rooms.routes,
                *InvitesApi(self._workspace, rooms).routes,
                Mount("/icons", icons),
                Mount("/", Pages(directory=PAGES, html=True)),
            ],
            # Stops other websites from reaching the app through a domain that points here.
            middleware=[
                Middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
            ],
        )

    async def state(self, request: Request) -> Json:
        return await run_in_threadpool(self._state)

    def _forget(self) -> None:
        """After an update, nothing from before it should be shown."""
        self._library = None
        self._jobs.forget()

    def _state(self) -> Json:
        if not self._workspace.is_ready():
            return {"ready": False}
        catalog = self._workspace.catalog()
        knowledge = self._load_knowledge()
        history = knowledge.history
        roles = {
            name: [r for r in Role if history.popularity.get(r, {}).get(name)]
            for name in catalog.names.values()
        }
        reviewed = self._workspace.report_names()
        return {
            "ready": True,
            "champions": [
                {
                    "key": key,
                    "name": name,
                    "roles": sorted(roles[name], key=lambda r: -history.popularity[r][name].games),
                    "edge": history.champion(name).value,
                    "games": history.champion(name).games,
                }
                for key, name in sorted(catalog.names.items(), key=lambda item: item[1])
            ],
            "teams": [{"name": t, "players": p} for t, p in sorted(history.rosters.items())],
            "accuracy": knowledge.draft_quality.accuracy,
            "gamesLearned": history.games,
            "newest": knowledge.newest and f"{knowledge.newest:%Y-%m-%d}",
            "habits": {"ban": knowledge.habit_quality.bans, "pick": knowledge.habit_quality.picks},
            "hasKey": self._workspace.has_riot_key(),
            "leaguePatch": installed_patch(),
            "patch": catalog.patch,
            "knowsFights": self._workspace.fights_file.is_file(),
            "replays": [_summary(r, reviewed) for r in self._replays().replays()],
            "reviewed": reviewed,
            "titles": {name: title for name in reviewed if (title := self._title(name))},
        }

    def _title(self, name: str) -> str | None:
        """Professional games are saved under an id nobody would recognise."""
        game = self._workspace.pro_library().find(name)
        if game is None:
            return None
        return (
            f"{game.draft.blue.team} against {game.draft.red.team}, "
            f"{game.league} game {game.number}, {game.played_at:%Y-%m-%d}"
        )

    async def draft(self, request: Request) -> Json:
        body = await request.json()
        teams = Teams(
            names={side: str(body["teams"][side]["name"]) for side in Side},
            players={
                side: {Role(r): str(p) for r, p in body["teams"][side]["players"].items()}
                for side in Side
            },
            first_pick=Side(body["firstPick"]),
            unavailable=tuple(map(str, body.get("unavailable", []))),
        )
        champions = [str(champion) for champion in body["champions"]]
        knowledge = await run_in_threadpool(self._load_knowledge)
        room = DraftRoom(
            knowledge.history, knowledge.draft_model, knowledge.habits, knowledge.timing
        )
        view = await run_in_threadpool(room.view, teams, champions)
        return dict(TypeAdapter(DraftView).dump_python(view, mode="json"))

    async def game(self, request: Request) -> Response:
        name = _safe(request.path_params["name"])
        file = self._workspace.report_file(name)
        if not file.is_file():
            return JSONResponse({"error": "This game has not been reviewed yet"}, 404)
        try:
            report = await run_in_threadpool(self._workspace.report(name).load)
            if report.format < REPORT_FORMAT:
                raise ValueError("made by an older version")
        except ValueError:
            problem = (
                "This game was reviewed with another version of LeagueAnalyst. Review it again"
            )
            return JSONResponse({"error": problem}, 409)
        return FileResponse(file, media_type="application/json")

    async def review(self, request: Request) -> Json:
        """Replays take a second. Videos take minutes, so those run in the background."""
        name = request.path_params["name"]
        path = await run_in_threadpool(self._find, name)
        if path.suffix.lower() == ".rofl":
            await run_in_threadpool(self._review_replay, path)
            return {"game": path.stem, "done": True}
        body = await request.json()
        request_ = ReviewRequest(
            path.resolve(),
            teams={side: str(body["teams"][side]) for side in Side},
            start=float(body.get("start") or 0),
            end=float(body["end"]) if body.get("end") else None,
        )
        self._jobs.start(path.stem, lambda: self._review_video(path.stem, request_))
        return {"game": path.stem, "done": False}

    async def job(self, request: Request) -> Json:
        job = self._jobs.get(request.path_params["name"])
        if job is None:
            raise ValueError("Nothing is running under this name")
        return {"done": job.done, "error": job.error}

    async def upload(self, request: Request) -> Json:
        name = request.path_params["name"]
        suffix = Path(name).suffix.lower()
        if suffix != ".rofl" and suffix not in VIDEOS:
            raise ValueError("Add a .rofl replay or a video file")
        self._workspace.uploads.mkdir(parents=True, exist_ok=True)
        target = self._workspace.uploads / f"{_safe(Path(name).stem)}{suffix}"
        unfinished = target.with_name(target.name + ".part")
        with unfinished.open("wb") as file:
            async for piece in request.stream():
                file.write(piece)
        unfinished.replace(target)
        return {"file": target.name, "video": suffix in VIDEOS}

    async def video(self, request: Request) -> Response:
        """Streams the video of a reviewed game, and nothing else on this computer."""
        name = _safe(request.path_params["name"])
        if self._workspace.report_file(name).is_file():
            report = await run_in_threadpool(self._workspace.report(name).load)
            if report.video and Path(report.video).is_file():
                return FileResponse(report.video)
        return Response(status_code=404)

    async def watch_in_league(self, request: Request) -> Json:
        """Opens one of the user's own replays in League, at a moment and on a player."""
        path = await run_in_threadpool(self._find, f"{request.path_params['name']}.rofl")
        body = await request.json()
        name = path.stem
        made, now = read_patch(path), installed_patch()
        if made and now and made != now:
            raise ValueError(f"This replay is from patch {made}, and League only plays {now} now")
        player = str(body["player"]) if body.get("player") else None
        second = float(body.get("second", 0))
        self._jobs.start(f"league {name}", lambda: ReplayPlayer().watch(path, second, player))
        return {"job": f"league {name}"}

    def _review_replay(self, path: Path) -> None:
        report = self._workspace.review_replay(self._load_knowledge())(path)
        self._workspace.report(_safe(path.stem)).save(report)

    def _review_video(self, name: str, request: ReviewRequest) -> None:
        with self._one_video_at_a_time:
            report = self._workspace.review_vod("worlds-2026", self._load_knowledge())(request)
        self._workspace.report(_safe(name)).save(report)

    def _find(self, name: str) -> Path:
        path = self._replays().find(name) or self._workspace.uploads / Path(name).name
        if not path.is_file():
            raise ValueError(f"{name} is not in your replay folder or uploads")
        return path

    def _replays(self) -> ReplayLibrary:
        if self._library is None:
            self._library = ReplayLibrary(self._folders, self._workspace.catalog())
        return self._library

    def _load_knowledge(self) -> Knowledge:
        """Loaded once, and again after the models are retrained."""
        file = self._workspace.knowledge_file
        version = file.stat().st_mtime if file.is_file() else 0.0
        if self._knowledge is None or self._knowledge[0] != version:
            self._knowledge = version, self._workspace.load_knowledge()
        return self._knowledge[1]


def _show[T](kind: type[T]) -> Callable[[T], Json]:
    adapter = TypeAdapter(kind)
    return lambda thing: dict(adapter.dump_python(thing, mode="json"))


def _summary(replay: SavedReplay, reviewed: list[str]) -> Json:
    me = replay.me
    return {
        "file": replay.path.name,
        "game": replay.path.stem,
        "savedAt": f"{replay.saved_at:%Y-%m-%d}",
        "minutes": round(replay.seconds / 60),
        "reviewed": replay.path.stem in reviewed,
        "champions": replay.champions,
        "patch": replay.patch,
        "me": me
        and {
            "champion": me.champion,
            "role": me.role,
            "won": me.won,
            "score": [me.kills, me.deaths, me.assists],
        },
    }


def _safe(name: str) -> str:
    """Leaves no way to point outside the folder."""
    return re.sub(r"[^\w.\- ]", "_", Path(name).name).strip(". ") or "game"
