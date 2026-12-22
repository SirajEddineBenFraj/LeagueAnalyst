"""Small helpers that build domain objects and sample data for tests."""

import csv
import random
from datetime import datetime, timedelta
from pathlib import Path

from league_analyst.domain.draft import Action, Draft, Role, Side, TeamDraft, draft_order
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
        checkpoints = tuple(Checkpoint(minute, gold) for minute, gold in golds)
        blue, red = (
            TeamDraft(f"T{t}", p, {role: f"T{t}-{role}" for role in Role})
            for t, p in zip(teams, picks, strict=True)
        )
        played_at = START + timedelta(hours=number)
        # Its own chances, so that how games are drafted never changes who wins them.
        drafting = random.Random(f"{seed} {number}")
        first = drafting.choice(list(Side))
        moves = _drafted(drafting, Draft(blue, red), first)
        season.append(
            Match(f"G{number}", played_at, Draft(blue, red), blue_won, checkpoints, first, moves)
        )
    return season


def _drafted(rng: random.Random, picks: Draft, first: Side) -> tuple[str, ...]:
    """T0 always bans "mid-7" first when it is free, and picks its support before the others."""
    taken = {*picks.blue.picks.values(), *picks.red.picks.values()}
    free = [f"{role}-{n}" for role in Role for n in range(8) if f"{role}-{n}" not in taken]
    rng.shuffle(free)
    left = {side: list(picks.side(side).picks.values()) for side in Side}
    for side in Side:
        rng.shuffle(left[side])
        if picks.side(side).team == "T0":
            left[side].sort(key=lambda champion: not champion.startswith("support"))
    moves = []
    for action, side in draft_order(first):
        if action is Action.PICK:
            moves.append(left[side].pop(0))
            continue
        wanted = picks.side(side).team == "T0" and "mid-7" in free
        moves.append(free.pop(free.index("mid-7") if wanted else 0))
    return tuple(moves)


def write_oracles_elixir(path: Path, matches: list[Match]) -> None:
    """Writes games in the layout of the real files, without the columns the project ignores."""
    stats = [f"golddiffat{minute}" for minute in (10, 15, 20, 25)]
    fields = ["gameid", "date", "side", "position", "teamname", "playername", "champion", "result"]
    numbers = {"gamelength": 1800, "total cs": 240, "totalgold": 12000, "dpm": 500, "vspm": 1}
    numbers |= {"deaths": 3, "game": 1, "patch": 16.24, "teamkills": 12}
    bans = [f"ban{number}" for number in range(1, 6)]
    picks = [f"pick{number}" for number in range(1, 6)]
    names = {"league": "LCK", "firstPick": 0} | dict.fromkeys([*bans, *picks], "")
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, [*fields, *stats, *numbers, *names, "firstdragon"])
        writer.writeheader()
        for game in matches:
            for side in Side:
                picked = game.draft.side(side)
                order = draft_order(game.first_pick)
                turns = [*zip(order, game.moves, strict=False)]
                made = {"firstPick": int(side is game.first_pick)}
                for action, columns in ((Action.BAN, bans), (Action.PICK, picks)):
                    mine = [champion for turn, champion in turns if turn == (action, side)]
                    made |= dict(zip(columns, mine, strict=False))
                shared = (
                    numbers
                    | names
                    | made
                    | {
                        "gameid": game.game_id,
                        "date": f"{game.played_at:%Y-%m-%d %H:%M:%S}",
                        "side": side.title(),
                        "teamname": picked.team,
                        "result": int(game.blue_won == (side is Side.BLUE)),
                        "firstdragon": int(side is Side.RED),
                    }
                )
                for role, champion in picked.picks.items():
                    player = {"playername": picked.players.get(role), "champion": champion}
                    writer.writerow(shared | player | {"position": POSITIONS[role]})
                sign = 1 if side is Side.BLUE else -1
                at = {f"golddiffat{p.minute}": sign * p.gold_lead for p in game.checkpoints}
                writer.writerow(shared | at | {"position": "team"})
