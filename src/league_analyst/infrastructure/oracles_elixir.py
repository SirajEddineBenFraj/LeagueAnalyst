"""Reads the yearly match files published by Oracle's Elixir (https://oracleselixir.com)."""

import logging
import math
from collections import defaultdict
from collections.abc import Iterator, Sequence
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from league_analyst.domain.draft import Action, Draft, Role, Side, TeamDraft, draft_order
from league_analyst.domain.match import Checkpoint, Match
from league_analyst.domain.players import Benchmarks, Stat
from league_analyst.domain.pro_games import LaneLead, ProGame
from league_analyst.domain.scouting import OBJECTIVES

logger = logging.getLogger(__name__)

ROLES = {
    "top": Role.TOP,
    "jng": Role.JUNGLE,
    "mid": Role.MID,
    "bot": Role.BOT,
    "sup": Role.SUPPORT,
}
MINUTES = (10, 15, 20, 25)
QUANTILE_STEPS = 20
CHECKPOINT_COLUMNS = [f"golddiffat{minute}" for minute in MINUTES]
COLUMNS = [
    "gameid",
    "date",
    "side",
    "position",
    "teamname",
    "playername",
    "champion",
    "result",
]
PICKS = [f"pick{number}" for number in range(1, 6)]
LANE_COLUMNS = [f"{what}diffat{at}" for what in ("gold", "cs", "xp") for at in (10, 15)]
BANS = [f"ban{number}" for number in range(1, 6)]
REQUIRED = ("champion", "teamname", "result")

type Row = dict[str, Any]


class OraclesElixirHistory:
    """Every game has twelve rows: five players and one team row for each side."""

    def __init__(self, files: Sequence[Path]) -> None:
        self._files = files

    def matches(self) -> Iterator[Match]:
        for file in self._files:
            yield from self._read(file)

    def pro_games(self) -> Iterator[ProGame]:
        """The same games as `matches`, with what a person looking for a game wants to see."""
        details = [
            "league",
            "patch",
            "game",
            "gamelength",
            "teamkills",
            *BANS,
            *LANE_COLUMNS,
            *PICKS,
        ]
        details += [f"first{name}" for name in OBJECTIVES]
        for file in self._files:
            for game_id, rows in self._games(file, {*COLUMNS, *details}):
                try:
                    match = _match(game_id, rows)
                    yield _pro_game(match, rows)
                except (KeyError, ValueError):
                    continue

    def benchmarks(self) -> Benchmarks:
        """What professionals reach in each role, from the worst games to the best."""
        columns = ["position", "gamelength", "total cs", "totalgold", "dpm", "vspm", "deaths"]
        rows = pd.concat([pd.read_csv(file, usecols=columns) for file in self._files])
        minutes = rows["gamelength"] / 60
        per_minute = pd.DataFrame(
            {
                Stat.CS: rows["total cs"] / minutes,
                Stat.GOLD: rows["totalgold"] / minutes,
                Stat.DAMAGE: rows["dpm"],
                Stat.VISION: rows["vspm"],
                Stat.DEATHS: rows["deaths"] / minutes,
            }
        )
        shares = [step / QUANTILE_STEPS for step in range(QUANTILE_STEPS + 1)]
        return Benchmarks(
            {
                role: {
                    stat: tuple(per_minute.loc[rows["position"] == name, stat].quantile(shares))
                    for stat in Stat
                    # Supports leave the minions to others.
                    if not (role is Role.SUPPORT and stat is Stat.CS)
                }
                for name, role in ROLES.items()
            }
        )

    def _read(self, file: Path) -> Iterator[Match]:
        skipped = 0
        wanted = {*COLUMNS, *CHECKPOINT_COLUMNS, "firstPick", "gamelength", *PICKS, *BANS}
        for game_id, game in self._games(file, wanted):
            try:
                yield _match(game_id, game)
            except (KeyError, ValueError):
                skipped += 1
        if skipped:
            logger.warning("Skipped %d incomplete games in %s", skipped, file.name)

    @staticmethod
    def _games(file: Path, wanted: set[str]) -> Iterator[tuple[str, list[Row]]]:
        rows = pd.read_csv(file, usecols=lambda column: column in wanted, low_memory=False)
        missing = set(COLUMNS) - set(rows.columns)
        if missing:
            raise ValueError(f"{file.name} is not an Oracle's Elixir file: no {sorted(missing)}")
        games: dict[str, list[Row]] = defaultdict(list)
        for row in rows.to_dict("records"):
            games[str(row["gameid"])].append({str(name): value for name, value in row.items()})
        yield from games.items()


def _pro_game(match: Match, rows: Sequence[Row]) -> ProGame:
    teams = {Side(row["side"].lower()): row for row in rows if row["position"] == "team"}
    first = teams[Side.BLUE]
    return ProGame(
        game_id=match.game_id,
        played_at=match.played_at,
        league=str(first["league"]),
        patch=str(first["patch"]),
        number=int(first["game"]) if not pd.isna(first["game"]) else 1,
        draft=match.draft,
        bans={
            side: tuple(str(row[ban]) for ban in BANS if not pd.isna(row[ban]))
            for side, row in teams.items()
        },
        winner=Side.BLUE if match.blue_won else Side.RED,
        seconds=int(first["gamelength"]),
        kills={side: int(row["teamkills"]) for side, row in teams.items()},
        lanes=dict(_lane_leads(rows)),
        pick_order={
            side: tuple(str(row[pick]) for pick in PICKS if not pd.isna(row.get(pick)))
            for side, row in teams.items()
        },
        firsts={
            name: side
            for name in OBJECTIVES
            for side, row in teams.items()
            if row.get(f"first{name}") == 1
        },
    )


def _lane_leads(rows: Sequence[Row]) -> Iterator[tuple[Role, LaneLead]]:
    for row in rows:
        if row["position"] == "team" or row["side"].lower() != Side.BLUE:
            continue
        numbers = [row.get(column, float("nan")) for column in LANE_COLUMNS]
        if any(pd.isna(number) for number in numbers):
            continue
        gold, gold_later, cs, cs_later, xp, xp_later = (int(number) for number in numbers)
        role = ROLES[row["position"]]
        yield role, LaneLead((gold, gold_later), (cs, cs_later), (xp, xp_later))


def _match(game_id: str, game: Sequence[Row]) -> Match:
    players = [row for row in game if row["position"] in ROLES]
    if len(players) != 10 or any(pd.isna(row[c]) for row in players for c in REQUIRED):
        raise ValueError("incomplete draft")
    blue = [row for row in players if row["side"] == "Blue"]
    red = [row for row in players if row["side"] == "Red"]
    draft = Draft(_team(blue), _team(red))
    first_pick, moves = _moves(game, draft)
    seconds = float(game[0].get("gamelength", "nan"))
    return Match(
        game_id=game_id,
        played_at=datetime.fromisoformat(str(game[0]["date"])),
        draft=draft,
        blue_won=bool(blue[0]["result"] == 1),
        checkpoints=_checkpoints(game),
        first_pick=first_pick,
        minutes=None if math.isnan(seconds) else seconds / 60,
        moves=moves,
    )


def _moves(game: Sequence[Row], draft: Draft) -> tuple[Side, tuple[str, ...]]:
    """Every ban and pick in order. No moves when one is missing or doesn't match the draft."""
    teams = {Side(row["side"].lower()): row for row in game if row["position"] == "team"}
    first = next((side for side, row in teams.items() if row.get("firstPick") == 1), None)
    if first is None or len(teams) < len(Side):
        return Side.BLUE, ()
    made = {
        (action, side): iter([row.get(column) for column in columns])
        for side, row in teams.items()
        for action, columns in ((Action.BAN, BANS), (Action.PICK, PICKS))
    }
    moves = [next(made[turn]) for turn in draft_order(first)]
    picks = {
        move
        for move, (action, _) in zip(moves, draft_order(first), strict=True)
        if action is Action.PICK
    }
    if len(set(moves)) < len(moves) or picks != {
        *draft.blue.picks.values(),
        *draft.red.picks.values(),
    }:
        return first, ()
    return first, tuple(str(move) for move in moves)


def _team(rows: Sequence[Row]) -> TeamDraft:
    if len({row["position"] for row in rows}) != len(ROLES):
        raise ValueError("a role is missing")
    return TeamDraft(
        str(rows[0]["teamname"]),
        picks={ROLES[row["position"]]: str(row["champion"]) for row in rows},
        players={
            ROLES[row["position"]]: str(row["playername"])
            for row in rows
            if not pd.isna(row["playername"])
        },
    )


def _checkpoints(game: Sequence[Row]) -> tuple[Checkpoint, ...]:
    """Some leagues publish no minute-by-minute numbers, so this can be empty."""
    team: Row = next((r for r in game if r["position"] == "team" and r["side"] == "Blue"), {})
    leads = [(minute, float(team.get(f"golddiffat{minute}", "nan"))) for minute in MINUTES]
    return tuple(Checkpoint(minute, lead) for minute, lead in leads if not math.isnan(lead))
