"""Keeps professional games in a small database, so the app opens without the large files."""

import sqlite3
from collections.abc import Iterable
from contextlib import closing
from pathlib import Path

from pydantic import TypeAdapter

from league_analyst.domain.pro_games import ProGame

GAME = TypeAdapter(ProGame)


class ProLibrary:
    def __init__(self, file: Path) -> None:
        self._file = file
        self._games: tuple[float, list[ProGame]] = (0.0, [])

    def save(self, games: Iterable[ProGame]) -> int:
        self._file.parent.mkdir(parents=True, exist_ok=True)
        rows = [(game.game_id, GAME.dump_json(game)) for game in games]
        with closing(sqlite3.connect(self._file)) as database, database:
            database.execute("CREATE TABLE IF NOT EXISTS games (id TEXT PRIMARY KEY, game BLOB)")
            database.execute("DELETE FROM games")
            database.executemany("INSERT OR REPLACE INTO games VALUES (?, ?)", rows)
        return len(rows)

    def games(self) -> list[ProGame]:
        """Read once, and again after an update."""
        if not self._file.is_file():
            return []
        version = self._file.stat().st_mtime
        if self._games[0] != version:
            with closing(sqlite3.connect(self._file)) as database:
                rows = database.execute("SELECT game FROM games").fetchall()
            self._games = version, [GAME.validate_json(row[0]) for row in rows]
        return self._games[1]

    def find(self, game_id: str) -> ProGame | None:
        """Looks up one game without loading the others."""
        if not self._file.is_file():
            return None
        with closing(sqlite3.connect(self._file)) as database:
            row = database.execute("SELECT game FROM games WHERE id = ?", (game_id,)).fetchone()
        return GAME.validate_json(row[0]) if row else None
