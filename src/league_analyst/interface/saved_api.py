"""Lists, saves and removes things people made. Plans and tier lists work the same way."""

from collections.abc import Callable
from typing import Any

from pydantic import TypeAdapter, ValidationError
from starlette.requests import Request
from starlette.routing import Route

from league_analyst.infrastructure.saved_files import SavedFiles
from league_analyst.interface.answers import answer

type Json = dict[str, Any]


class SavedApi[T]:
    def __init__(
        self, name: str, kind: type[T], files: SavedFiles[T], show: Callable[[T], Json]
    ) -> None:
        """`name` is the plural in the address, like "plans"."""
        self._name = name
        self._kind = kind
        self._files = files
        self._show = show

    @property
    def routes(self) -> list[Route]:
        address = f"/api/{self._name}"
        return [
            Route(address, answer(self.all)),
            Route(f"{address}/{{file}}", answer(self.save), methods=["PUT"]),
            Route(f"{address}/{{file}}", answer(self.delete), methods=["DELETE"]),
        ]

    async def all(self, request: Request) -> Json:
        found = {}
        for file in self._files.names():
            try:
                found[file] = self._show(self._files.load(file))
            except ValueError:
                # A file somebody edited by hand must not hide the others.
                continue
        return {self._name: found}

    async def save(self, request: Request) -> Json:
        thing = parse(self._kind, await request.json())
        self._files.save(request.path_params["file"], thing)
        return {"saved": self._show(thing)}

    async def delete(self, request: Request) -> Json:
        self._files.delete(request.path_params["file"])
        return {}


def parse[T](kind: type[T], body: Json) -> T:
    """Says what is wrong in the words of the rule that was broken."""
    try:
        return TypeAdapter(kind).validate_python(body)
    except ValidationError as error:
        problem = error.errors()[0]["msg"].removeprefix("Value error, ")
        raise ValueError(problem) from error
