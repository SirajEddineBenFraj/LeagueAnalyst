"""Reads the yearly match files published by Oracle's Elixir (https://oracleselixir.com)."""

import logging
import math
from collections import defaultdict
from collections.abc import Iterator, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from league_analyst.domain.draft import Draft, Role, TeamDraft
from league_analyst.domain.match import Checkpoint, Match

logger = logging.getLogger(__name__)

ROLES = {
    "top": Role.TOP,
    "jng": Role.JUNGLE,
    "mid": Role.MID,
    "bot": Role.BOT,
    "sup": Role.SUPPORT,
}
MINUTES = (10, 15, 20, 25)
CHECKPOINT_COLUMNS = [
    f"{stat}at{minute}" for minute in MINUTES for stat in ("golddiff", "kills", "opp_kills")
]
COLUMNS = ["gameid", "date", "side", "position", "teamname", "champion", "result"]
REQUIRED = ("champion", "teamname", "result")

type Row = dict[str, Any]


class OraclesElixirHistory:
    """Every game has twelve rows: five players and one team row for each side."""

    def __init__(self, files: Sequence[Path]) -> None:
        self._files = files

    def matches(self) -> Iterator[Match]:
        for file in self._files:
            yield from self._read(file)

    def _read(self, file: Path) -> Iterator[Match]:
        wanted = {*COLUMNS, *CHECKPOINT_COLUMNS}
        rows = pd.read_csv(file, usecols=lambda column: column in wanted, low_memory=False)
        missing = set(COLUMNS) - set(rows.columns)
        if missing:
            raise ValueError(f"{file.name} is not an Oracle's Elixir file: no {sorted(missing)}")
        games: dict[str, list[Row]] = defaultdict(list)
        for row in rows.to_dict("records"):
            games[str(row["gameid"])].append({str(name): value for name, value in row.items()})
        skipped = 0
        for game_id, game in games.items():
            try:
                yield _match(game_id, game)
            except (KeyError, ValueError):
                skipped += 1
        if skipped:
            logger.warning("Skipped %d incomplete games in %s", skipped, file.name)


def _match(game_id: str, game: Sequence[Row]) -> Match:
    players = [row for row in game if row["position"] in ROLES]
    if len(players) != 10 or any(pd.isna(row[c]) for row in players for c in REQUIRED):
        raise ValueError("incomplete draft")
    blue = [row for row in players if row["side"] == "Blue"]
    red = [row for row in players if row["side"] == "Red"]
    return Match(
        game_id=game_id,
        played_at=datetime.fromisoformat(str(game[0]["date"])),
        draft=Draft(_team(blue), _team(red)),
        blue_won=bool(blue[0]["result"] == 1),
        checkpoints=_checkpoints(game),
    )


def _team(players: Sequence[Row]) -> TeamDraft:
    if not players:
        raise ValueError("no players on one side")
    picks = {ROLES[row["position"]]: str(row["champion"]) for row in players}
    return TeamDraft(str(players[0]["teamname"]), picks)


def _checkpoints(game: Sequence[Row]) -> tuple[Checkpoint, ...]:
    """Some leagues publish no minute-by-minute numbers, so this can be empty."""
    team: Row = next((r for r in game if r["position"] == "team" and r["side"] == "Blue"), {})
    checkpoints = []
    for minute in MINUTES:
        gold, kills, deaths = (
            float(team.get(f"{stat}at{minute}", "nan"))
            for stat in ("golddiff", "kills", "opp_kills")
        )
        if not math.isnan(gold + kills + deaths):
            checkpoints.append(Checkpoint(minute, gold, kills - deaths))
    return tuple(checkpoints)
