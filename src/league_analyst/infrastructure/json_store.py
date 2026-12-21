"""Keeps dataclasses in readable JSON files."""

from pathlib import Path

from pydantic import TypeAdapter


class JsonStore[T]:
    """Saves and loads one kind of dataclass, checking its shape on the way in."""

    def __init__(self, kind: type[T], path: Path) -> None:
        self._adapter: TypeAdapter[T] = TypeAdapter(kind)
        self._path = path

    def save(self, value: T) -> None:
        self._path.parent.mkdir(parents=True, exist_ok=True)
        unfinished = self._path.with_suffix(".part")
        unfinished.write_bytes(self._adapter.dump_json(value))
        unfinished.replace(self._path)

    def load(self) -> T:
        return self._adapter.validate_json(self._path.read_bytes())
