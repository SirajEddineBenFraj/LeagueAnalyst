"""Streams local videos to the browser in pieces. Streamlit would load whole files into memory."""

import secrets
import time
from pathlib import Path
from threading import Thread

import uvicorn
from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.requests import Request
from starlette.responses import FileResponse
from starlette.routing import Route

START_TIMEOUT_SECONDS = 10


class MediaServer:
    """Reachable from this computer only, and only for files that were given a link."""

    def __init__(self) -> None:
        self._links: dict[Path, str] = {}
        app = Starlette(routes=[Route("/{token}", self._send)])
        self._server = uvicorn.Server(
            uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning")
        )
        Thread(target=self._server.run, daemon=True).start()
        deadline = time.monotonic() + START_TIMEOUT_SECONDS
        while not self._server.started:
            if time.monotonic() > deadline:
                raise RuntimeError("The video server did not start")
            time.sleep(0.01)
        self._port = self._server.servers[0].sockets[0].getsockname()[1]

    def link(self, path: Path) -> str:
        token = self._links.setdefault(path.resolve(), secrets.token_urlsafe(16))
        return f"http://127.0.0.1:{self._port}/{token}"

    def stop(self) -> None:
        self._server.should_exit = True

    def _send(self, request: Request) -> FileResponse:
        for path, token in self._links.items():
            if secrets.compare_digest(token, request.path_params["token"]) and path.is_file():
                return FileResponse(path)
        raise HTTPException(404)
