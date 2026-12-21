"""Reads League of Legends replay files (.rofl).

Only the end-of-game numbers are readable. What happens minute by minute is encrypted, so that
comes from Riot's match service instead, using the match ID in the file's name.
"""

import json
import re
import struct
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from league_analyst.domain.draft import Role, Side
from league_analyst.domain.players import PlayerResult, Stat

MAGIC = b"RIOT"
OLD_METADATA = b'{"gameLength"'
PATCH = re.compile(rb"(\d+\.\d+)\.\d+\.\d+")
HEADER_BYTES = 1000
MATCH_ID = re.compile(r"([A-Z]{2,4}\d?)[-_](\d{6,})")
SIDES = {"100": Side.BLUE, "200": Side.RED}
ROLES = {
    "TOP": Role.TOP,
    "JUNGLE": Role.JUNGLE,
    "MIDDLE": Role.MID,
    "BOTTOM": Role.BOT,
    "UTILITY": Role.SUPPORT,
}
SHORTEST_GAME_SECONDS = 300
LARGEST_METADATA = 1_000_000


class ReplayError(ValueError):
    pass


@dataclass(frozen=True)
class Replay:
    match_id: str | None
    seconds: float
    players: tuple[PlayerResult, ...]
    """Champions are Riot's internal names, such as MonkeyKing."""
    accounts: tuple[str, ...]
    """Who each player is, in the same order: an account ID, or a name in files before 2024."""
    patch: str | None = None
    """Like "16.24". League only plays replays of the patch it is on."""


def read_replay(path: Path) -> Replay:
    metadata = _metadata(path)
    seconds = float(metadata["gameLength"]) / 1000
    rows = json.loads(metadata["statsJson"])
    if len(rows) != len(Side) * len(Role) or seconds < SHORTEST_GAME_SECONDS:
        raise ReplayError(f"{path.name} is not a finished 5v5 game")
    try:
        players = tuple(_player(row, seconds / 60) for row in rows)
    except KeyError as error:
        raise ReplayError(f"{path.name} is not a Summoner's Rift game with five roles") from error
    if len({(player.side, player.role) for player in players}) != len(players):
        raise ReplayError(f"{path.name} doesn't say who played which role")
    found = MATCH_ID.search(path.name)
    return Replay(
        match_id=f"{found[1]}_{found[2]}" if found else None,
        seconds=seconds,
        players=players,
        accounts=tuple(row.get("PUUID") or row.get("NAME", "").casefold() for row in rows),
        patch=read_patch(path),
    )


def read_patch(path: Path) -> str | None:
    with path.open("rb") as file:
        found = PATCH.search(file.read(HEADER_BYTES))
    return found[1].decode() if found else None


def _metadata(path: Path) -> dict[str, Any]:
    data = path.read_bytes()
    if not data.startswith(MAGIC):
        raise ReplayError(f"{path.name} is not a League of Legends replay")
    try:
        # Since patch 14.9 the numbers sit at the end, followed by their length.
        (size,) = struct.unpack("<I", data[-4:])
        tail = data[-4 - size : -4]
        if tail.startswith(b"{"):
            return dict(json.loads(tail))
        start = data.index(OLD_METADATA)
        text = data[start : start + LARGEST_METADATA].decode("utf-8", errors="replace")
        return dict(json.JSONDecoder().raw_decode(text)[0])
    except (ValueError, struct.error) as error:
        raise ReplayError(f"{path.name} has no readable results. It may be damaged") from error


def _player(row: dict[str, str], minutes: float) -> PlayerResult:
    def number(*names: str) -> int:
        return sum(int(row.get(name) or 0) for name in names)

    return PlayerResult(
        name=row.get("RIOT_ID_GAME_NAME") or row.get("NAME") or "Unknown",
        side=SIDES[row["TEAM"]],
        role=ROLES[row.get("TEAM_POSITION") or row["INDIVIDUAL_POSITION"]],
        champion=row["SKIN"],
        won=row["WIN"] == "Win",
        kills=number("CHAMPIONS_KILLED"),
        deaths=number("NUM_DEATHS"),
        assists=number("ASSISTS"),
        per_minute={
            Stat.CS: number("MINIONS_KILLED", "NEUTRAL_MINIONS_KILLED") / minutes,
            Stat.GOLD: number("GOLD_EARNED") / minutes,
            Stat.DAMAGE: number("TOTAL_DAMAGE_DEALT_TO_CHAMPIONS") / minutes,
            Stat.VISION: number("VISION_SCORE") / minutes,
            Stat.DEATHS: number("NUM_DEATHS") / minutes,
        },
    )
