"""What professional players built lately, from Leaguepedia."""

import json
import time
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from league_analyst.domain.draft import Role
from league_analyst.domain.items import Item
from league_analyst.infrastructure.leaguepedia import MOST_ROWS, Leaguepedia

KEEP_SECONDS = 24 * 3600
FIELDS = (
    "Champion=champion,Items=items,IngameRole=role,PlayerWin=won,KeystoneRune=rune,"
    "Link=player,Team=team,TeamVs=against,DateTime_UTC=at"
)
ROLES = {
    "Top": Role.TOP,
    "Jungle": Role.JUNGLE,
    "Mid": Role.MID,
    "Bot": Role.BOT,
    "Support": Role.SUPPORT,
}
GAMES_PER_CHAMPION = 40
LATEST = timedelta(days=90)
LATEST_ROWS = 2000
"""Two hundred games."""

type Json = dict[str, Any]


@dataclass(frozen=True)
class ProBuild:
    champion: str
    role: Role
    player: str
    team: str
    against: str
    played_at: str
    won: bool
    keystone: str
    items: tuple[int, ...]


class ProBuilds:
    def __init__(self, wiki: Leaguepedia, folder: Path, items: Mapping[int, Item]) -> None:
        self._wiki = wiki
        self._folder = folder
        self._items = items
        self._numbers = {item.name: number for number, item in items.items()}

    def of(self, champion: str) -> list[ProBuild]:
        name = champion.replace('"', "")
        return self._ask(f"champion-{name}", f'Champion="{name}"', GAMES_PER_CHAMPION)

    def finished_items(self) -> Iterator[tuple[str, Role, bool]]:
        """Every finished item in the newest professional games."""
        since = datetime.now(UTC) - LATEST
        where = f'DateTime_UTC >= "{since:%Y-%m-%d}"'
        for build in self._ask("latest", where, LATEST_ROWS):
            for number in set(build.items):
                if self._items[number].is_finished:
                    yield self._items[number].name, build.role, build.won

    def _ask(self, name: str, where: str, rows: int) -> list[ProBuild]:
        safe = "".join(letter for letter in name if letter.isalnum() or letter == "-")
        file = self._folder / f"builds-{safe}.json"
        if file.is_file() and time.time() - file.stat().st_mtime < KEEP_SECONDS:
            found = json.loads(file.read_text(encoding="utf-8"))
        else:
            order = "DateTime_UTC DESC"
            found = []
            for skip in range(0, rows, MOST_ROWS):
                page = self._wiki.query("ScoreboardPlayers", FIELDS, where, order, rows, skip)
                found += page
                if len(page) < MOST_ROWS:
                    break
            self._folder.mkdir(parents=True, exist_ok=True)
            file.write_text(json.dumps(found), encoding="utf-8")
        return [self._read(row) for row in found if row["role"] in ROLES]

    def _read(self, row: Json) -> ProBuild:
        names = (row["items"] or "").split(";")
        return ProBuild(
            champion=row["champion"],
            role=ROLES[row["role"]],
            player=str(row["player"] or "").partition(" (")[0],
            team=row["team"] or "",
            against=row["against"] or "",
            played_at=str(row["at"])[:10],
            won=row["won"] == "Yes",
            keystone=row["rune"] or "",
            items=tuple(self._numbers[name] for name in names if name in self._numbers),
        )
