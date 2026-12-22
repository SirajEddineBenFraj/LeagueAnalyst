"""Keeps dataclasses in readable JSON files."""

import time
from collections.abc import Callable
from pathlib import Path

from pydantic import TypeAdapter

SECONDS_TO_WAIT = 1.0


def _patiently[R](work: Callable[[], R]) -> R:
    """Windows refuses a file for a moment while another part of the app has it open."""
    until = time.monotonic() + SECONDS_TO_WAIT
    while True:
        try:
            return work()
        except PermissionError:
            if time.monotonic() > until:
                raise
            time.sleep(0.005)


class JsonStore[T]:
    """Saves and loads one kind of dataclass, checking its shape on the way in."""

    def __init__(self, kind: type[T], path: Path) -> None:
        self._adapter: TypeAdapter[T] = TypeAdapter(kind)
        self._path = path

    def save(self, value: T) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        unfinished = self._path.with_suffix(".part")
        unfinished.write_bytes(self._adapter.dump_json(value))
        _patiently(lambda: unfinished.replace(self._path))

    def load(self) -> T:
        return self._adapter.validate_json(_patiently(self._path.read_bytes))
