"""Keeps things people made, such as series plans and tier lists, one file for each."""

import re
from pathlib import Path

from league_analyst.infrastructure.json_store import JsonStore


class SavedFiles[T]:
    def __init__(self, kind: type[T], folder: Path) -> None:
        self._kind = kind
        self._folder = folder

    def names(self) -> list[str]:
        """Newest first."""
        files = self._folder.glob("*.json")
        return [f.stem for f in sorted(files, key=lambda f: f.stat().st_mtime, reverse=True)]

    def load(self, name: str) -> T:
        return self._store(name).load()

    def save(self, name: str, thing: T) -> None:
        self._store(name).save(thing)

    def delete(self, name: str) -> None:
        self._file(name).unlink(missing_ok=True)

    def _store(self, name: str) -> JsonStore[T]:
        return JsonStore(self._kind, self._file(name))

    def _file(self, name: str) -> Path:
        if not re.fullmatch(r"[\w-]{1,64}", name):
            raise ValueError("This name can only have letters, numbers, - and _")
        return self._folder / f"{name}.json"
