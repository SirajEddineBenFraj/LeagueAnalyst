"""The parts of the app about whole series: saved plans, and drafts against someone else."""

import asyncio
import atexit
import shutil
import socket
import subprocess
import threading
import time
from collections.abc import Callable
from typing import Any

import uvicorn
from pydantic import TypeAdapter, ValidationError
from starlette.applications import Starlette
from starlette.requests import Request
from starlette.responses import FileResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles

from league_analyst.domain.room import Room
from league_analyst.domain.series import Series
from league_analyst.infrastructure.plan_store import PlanStore
from league_analyst.interface.answers import PAGES, Pages, answer
from league_analyst.interface.workspace import Workspace

WAIT_SECONDS = 20
CHECK_SECONDS = 0.15
MOST_ROOMS = 20
TURN_SECONDS = (15, 120)
TUNNEL = "cloudflared"

type Json = dict[str, Any]

SERIES = TypeAdapter(Series)


class PlansApi:
    def __init__(self, store: PlanStore) -> None:
        self._store = store

    @property
    def routes(self) -> list[Route]:
        return [
            Route("/api/plans", answer(self.all)),
            Route("/api/plans/{name}", answer(self.save), methods=["PUT"]),
            Route("/api/plans/{name}", answer(self.delete), methods=["DELETE"]),
        ]

    async def all(self, request: Request) -> Json:
        plans = {}
        for name in self._store.names():
            try:
                plans[name] = _dump(self._store.load(name))
            except ValueError:
                # A file somebody edited by hand must not hide the others.
                continue
        return {"plans": plans}

    async def save(self, request: Request) -> Json:
        series = _read(await request.json())
        self._store.save(request.path_params["name"], series)
        return {"plan": _dump(series)}

    async def delete(self, request: Request) -> Json:
        self._store.delete(request.path_params["name"])
        return {}


class RoomsApi:
    """Safe to show to other people: it knows rooms, and nothing else about this computer."""

    def __init__(self, champions: Callable[[], dict[str, str]]) -> None:
        """`champions` gives every champion's name by its key."""
        self._champions = champions
        self._rooms: dict[str, Room] = {}

    @property
    def routes(self) -> list[Route]:
        return [
            Route("/champions", answer(self.champions)),
            Route("/rooms/{room}", answer(self.watch)),
            Route("/rooms/{room}/{action}", answer(self.act), methods=["POST"]),
        ]

    def open(self, series: Series, seconds: int) -> Room:
        low, high = TURN_SECONDS
        room = Room(series, min(max(seconds, low), high))
        self._rooms[room.name] = room
        while len(self._rooms) > MOST_ROOMS:
            del self._rooms[next(iter(self._rooms))]
        return room

    async def champions(self, request: Request) -> Json:
        names = self._champions()
        return {"champions": [{"key": key, "name": name} for key, name in names.items()]}

    async def watch(self, request: Request) -> Json:
        """Answers as soon as something changes after the version the page already has."""
        room = self._find(request)
        known = int(request.query_params.get("after", -1))
        until = time.monotonic() + WAIT_SECONDS
        while room.version <= known and time.monotonic() < until:
            room.tick(time.time())
            await asyncio.sleep(CHECK_SECONDS)
        return self._show(room, request)

    async def act(self, request: Request) -> Json:
        room = self._find(request)
        seat = room.seat_of(request.headers.get("x-seat", ""))
        if seat is None:
            raise ValueError("Only the two teams can do this")
        body = await request.json()
        action, now = request.path_params["action"], time.time()
        if action == "join":
            room.join(seat, now)
        elif action == "result":
            room.finish_game(bool(body["firstTeamWon"]), now)
        elif action in ("hover", "lock"):
            champion = str(body["champion"])
            if champion not in self._champions().values():
                raise ValueError(f"There is no champion called {champion[:30]}")
            if action == "hover":
                room.hover(seat, champion)
            else:
                room.lock(seat, champion, now)
        else:
            raise ValueError("A room can't do that")
        return self._show(room, request)

    def _find(self, request: Request) -> Room:
        room = self._rooms.get(request.path_params["room"])
        if room is None:
            raise ValueError("This room is closed. Ask for a new link")
        return room

    @staticmethod
    def _show(room: Room, request: Request) -> Json:
        turn = room.turn
        return {
            "series": _dump(room.series),
            "seat": room.seat_of(request.headers.get("x-seat", "")),
            "joined": sorted(room.joined),
            "hovered": room.hovered,
            "turn": turn and {"action": turn[0], "side": turn[1], "seat": turn[2]},
            "secondsLeft": room.deadline and max(0.0, room.deadline - time.time()),
            "secondsPerTurn": room.seconds_per_turn,
            "version": room.version,
        }


class InvitesApi:
    """Opens rooms, and lets other people in when the user asks for that."""

    def __init__(self, workspace: Workspace, rooms: RoomsApi) -> None:
        self._workspace = workspace
        self._rooms = rooms
        self._ports: dict[str, int] = {}
        self._tunnel: str | None = None

    @property
    def routes(self) -> list[Route]:
        return [
            Route("/api/rooms", answer(self.open), methods=["POST"]),
            Route("/api/rooms/share", answer(self.share), methods=["POST"]),
        ]

    async def open(self, request: Request) -> Json:
        body = await request.json()
        room = self._rooms.open(_read(body["series"]), int(body.get("seconds", 30)))
        return {"room": room.name, "keys": room.keys, "canTunnel": bool(shutil.which(TUNNEL))}

    async def share(self, request: Request) -> Json:
        """Either to the same network, or to the Internet through a Cloudflare tunnel."""
        to_internet = (await request.json())["to"] == "internet"
        if to_internet and not shutil.which(TUNNEL):
            raise ValueError("Install the tunnel first: winget install Cloudflare.cloudflared")
        # A tunnel runs on this computer, so only the same-network option opens a port to others.
        port = self._serve("127.0.0.1" if to_internet else "")
        if not to_internet:
            return {"address": f"http://{_own_address()}:{port}"}
        self._tunnel = self._tunnel or await asyncio.to_thread(_open_tunnel, port)
        return {"address": self._tunnel}

    def _serve(self, host: str) -> int:
        """A second server with only the rooms on it. The app itself stays private."""
        if host not in self._ports:
            listener = socket.create_server((host, 0))
            self._ports[host] = int(listener.getsockname()[1])
            settings = uvicorn.Config(self.public_app(), log_level="warning")
            server = uvicorn.Server(settings)
            threading.Thread(target=server.run, args=([listener],), daemon=True).start()
        return self._ports[host]

    def public_app(self) -> Starlette:
        icons = StaticFiles(directory=self._workspace.champions, check_dir=False)

        async def page(request: Request) -> FileResponse:
            return FileResponse(PAGES / "room.html")

        return Starlette(
            routes=[
                Route("/", page),
                *self._rooms.routes,
                Mount("/icons", icons),
                Mount("/", Pages(directory=PAGES)),
            ]
        )


def _own_address() -> str:
    """This computer's address on its network. Nothing is sent to find it out."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
        try:
            probe.connect(("192.0.2.1", 1))
        except OSError:
            return "localhost"
        return str(probe.getsockname()[0])


def _open_tunnel(port: int) -> str:
    command = [TUNNEL, "tunnel", "--url", f"http://localhost:{port}"]
    process = subprocess.Popen(command, stderr=subprocess.PIPE, text=True)
    atexit.register(process.terminate)
    for line in process.stderr or ():
        words = [word for word in line.split() if word.endswith(".trycloudflare.com")]
        if words:
            # Keeps reading, because the program stops when nobody does.
            threading.Thread(target=lambda: list(process.stderr or ()), daemon=True).start()
            return words[0]
    raise ValueError("The tunnel didn't open. Try again in a minute")


def _read(body: Json) -> Series:
    try:
        return SERIES.validate_python(body)
    except ValidationError as error:
        problem = error.errors()[0]["msg"].removeprefix("Value error, ")
        raise ValueError(problem) from error


def _dump(series: Series) -> Json:
    content = dict(SERIES.dump_python(series, mode="json"))
    content["used"] = [series.used_before(number) for number in range(len(series.games) + 1)]
    content["score"] = series.score
    content["over"] = series.is_over
    return content
