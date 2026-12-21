"""Small helpers that build domain objects and sample data for tests."""

import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

from league_analyst.domain.draft import Draft, Role, Side, TeamDraft
from league_analyst.domain.logistic import sigmoid
from league_analyst.domain.match import Checkpoint, Match

START = datetime(2026, 1, 1)
POSITIONS = {"top": "top", "jungle": "jng", "mid": "mid", "bot": "bot", "support": "sup"}


def team(name: str = "Blue Team", prefix: str = "B", **picks: str) -> TeamDraft:
    return TeamDraft(name, {role: picks.get(role, f"{prefix}-{role}") for role in Role})


def draft(blue: TeamDraft | None = None, red: TeamDraft | None = None) -> Draft:
    return Draft(blue or team(), red or team("Red Team", "R"))


def match(game: int = 0, blue_won: bool = True, picks: Draft | None = None) -> Match:
    return Match(f"G{game}", START + timedelta(hours=game), picks or draft(), blue_won)


def simulated_season(games: int, seed: int = 1) -> list[Match]:
    """A season with known truths: T0 is the best team, and "bot-0" with "support-0" is a duo
    that wins far more than its parts."""
    rng = random.Random(seed)
    season = []
    for number in range(games):
        teams = rng.sample(range(10), 2)
        picks = [dict.fromkeys(Role, "") for _ in Side]
        for role in Role:
            for picked, champion in zip(picks, rng.sample(range(8), 2), strict=True):
                picked[role] = f"{role}-{champion}"
        lead = 0.25 * (teams[1] - teams[0]) + 0.15
        for sign, picked in zip((1, -1), picks, strict=True):
            if picked[Role.BOT] == "bot-0" and picked[Role.SUPPORT] == "support-0":
                lead += sign * 2.0
        blue_won = rng.random() < sigmoid(lead)
        swing = 90 if blue_won else -90
        golds = [(minute, swing * minute + rng.gauss(0, 1500)) for minute in (10, 15, 20, 25)]
        checkpoints = tuple(Checkpoint(minute, gold, gold / 900) for minute, gold in golds)
        blue, red = (TeamDraft(f"T{t}", p) for t, p in zip(teams, picks, strict=True))
        played_at = START + timedelta(hours=number)
        season.append(Match(f"G{number}", played_at, Draft(blue, red), blue_won, checkpoints))
    return season


def write_oracles_elixir(path: Path, matches: list[Match]) -> None:
    """Writes games in the layout of the real files, without the columns the project ignores."""
    stats = [f"{s}at{m}" for m in (10, 15, 20, 25) for s in ("golddiff", "kills", "opp_kills")]
    fields = ["gameid", "date", "side", "position", "teamname", "champion", "result", *stats]
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fields)
        writer.writeheader()
        for game in matches:
            for side in Side:
                picked = game.draft.side(side)
                shared = {
                    "gameid": game.game_id,
                    "date": f"{game.played_at:%Y-%m-%d %H:%M:%S}",
                    "side": side.title(),
                    "teamname": picked.team,
                    "result": int(game.blue_won == (side is Side.BLUE)),
                }
                for role, champion in picked.picks.items():
                    writer.writerow(shared | {"position": POSITIONS[role], "champion": champion})
                sign = 1 if side is Side.BLUE else -1
                at = {}
                for point in game.checkpoints:
                    at[f"golddiffat{point.minute}"] = sign * point.gold_lead
                    at[f"killsat{point.minute}"] = max(0.0, sign * point.kill_lead)
                    at[f"opp_killsat{point.minute}"] = max(0.0, -sign * point.kill_lead)
                writer.writerow(shared | at | {"position": "team"})
