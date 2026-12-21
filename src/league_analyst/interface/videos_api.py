"""The part of the app about videos that follow one player."""

from dataclasses import asdict
from typing import Any

from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.routing import Route

from league_analyst.domain.draft import Role
from league_analyst.infrastructure.youtube import Subject
from league_analyst.interface.answers import answer
from league_analyst.interface.workspace import Workspace

type Json = dict[str, Any]


class VideosApi:
    def __init__(self, workspace: Workspace) -> None:
        self._workspace = workspace

    @property
    def routes(self) -> list[Route]:
        return [
            Route("/api/videos", answer(self.find), methods=["POST"]),
            Route("/api/videos/pin", answer(self.pin), methods=["POST"]),
            Route("/api/videos/unpin", answer(self.unpin), methods=["POST"]),
        ]

    async def find(self, request: Request) -> Json:
        subject = _subject(await request.json())
        youtube = self._workspace.youtube()
        found = await run_in_threadpool(youtube.find, subject)
        return {
            "pinned": [asdict(video) for video in youtube.pinned(subject)],
            "found": [asdict(video) for video in found],
            "hasKey": youtube.has_key,
            "page": youtube.page(subject),
        }

    async def pin(self, request: Request) -> Json:
        body = await request.json()
        start = body.get("start")
        video = await run_in_threadpool(
            self._workspace.youtube().pin,
            _subject(body),
            str(body["link"]),
            None if start is None else float(start),
        )
        return {"video": asdict(video)}

    async def unpin(self, request: Request) -> Json:
        body = await request.json()
        self._workspace.youtube().unpin(_subject(body), str(body["video"]))
        return {}


def _subject(body: Json) -> Subject:
    return Subject(
        Role(body["role"]), str(body["me"]), str(body["them"]) if body.get("them") else None
    )
