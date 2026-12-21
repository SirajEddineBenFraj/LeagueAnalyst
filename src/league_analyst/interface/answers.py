"""Turns results into JSON, and expected problems into messages people can act on."""

import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

from starlette.requests import Request
from starlette.responses import JSONResponse, Response
from starlette.staticfiles import StaticFiles

OWN_REQUEST = "x-league-analyst"
PAGES = Path(__file__).with_name("web")


class Pages(StaticFiles):
    """The app's own files. Browsers must ask whether they changed, or an update would leave old
    styles next to new code."""

    def file_response(self, *args: Any, **options: Any) -> Response:
        response = super().file_response(*args, **options)
        response.headers["Cache-Control"] = "no-cache"
        return response


def answer(
    handler: Callable[[Request], Awaitable[dict[str, Any]]],
) -> Callable[[Request], Awaitable[Response]]:
    async def endpoint(request: Request) -> Response:
        # Other websites cannot set this header, so they cannot change anything here.
        if request.method != "GET" and OWN_REQUEST not in request.headers:
            return JSONResponse({"error": "Only the app itself can do this"}, 403)
        try:
            return JSONResponse(await handler(request))
        except (KeyError, json.JSONDecodeError):
            return JSONResponse({"error": "Something is missing from the request"}, 400)
        except (ValueError, OSError, RuntimeError) as error:
            return JSONResponse({"error": str(error)}, 400)

    return endpoint
