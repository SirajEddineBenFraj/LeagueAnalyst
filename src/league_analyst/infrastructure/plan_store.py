"""Keeps series plans, one file for each."""

import re
from pathlib import Path

from league_analyst.domain.series import Series
from league_analyst.infrastructure.json_store import JsonStore


class PlanStore:
    def __init__(self, folder: Path) -> None:
        self._folder = folder

    def names(self) -> list[str]:
        """Newest first."""
        files = self._folder.glob("*.json")
        return [f.stem for f in sorted(files, key=lambda f: f.stat().st_mtime, reverse=True)]

    def load(self, name: str) -> Series:
        return self._store(name).load()

    def save(self, name: str, series: Series) -> None:
        self._store(name).save(series)

    def delete(self, name: str) -> None:
        self._file(name).unlink(missing_ok=True)

    def _store(self, name: str) -> JsonStore[Series]:
        return JsonStore(Series, self._file(name))

    def _file(self, name: str) -> Path:
        if not re.fullmatch(r"[\w-]{1,64}", name):
            raise ValueError("A plan's name can only have letters, numbers, - and _")
        return self._folder / f"{name}.json"
