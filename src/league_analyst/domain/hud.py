"""What the scoreboard says in a single frame. Anything unreadable is None."""

import re
from dataclasses import dataclass

GOLD_THEN_COUNT = re.compile(r"^(\d{1,3}\.\d)[Kk](\d{1,2})$")
CLOCK_THEN_COUNT = re.compile(r"^(\d{1,2})[:.](\d{2})(\d{1,3})$")
LOOKALIKES = str.maketrans({"O": "0", "o": "0", "I": "1", "l": "1", "S": "5", " ": None})


@dataclass(frozen=True)
class TeamReading:
    gold: int | None = None
    kills: int | None = None
    towers: int | None = None
    dragons: int | None = None


@dataclass(frozen=True)
class HudReading:
    video_second: float
    clock: int | None
    """Game time in seconds. None when no scoreboard is on screen, as in replays."""
    blue: TeamReading
    red: TeamReading


def parse_gold_and_towers(text: str) -> tuple[int, int] | None:
    """'64.0K7' is 64,000 gold and 7 towers."""
    found = GOLD_THEN_COUNT.match(text.translate(LOOKALIKES))
    return (round(float(found[1]) * 1000), int(found[2])) if found else None


def parse_clock_and_kills(text: str) -> tuple[int, int] | None:
    """'33:1213' is 33:12 on the clock and 13 kills."""
    found = CLOCK_THEN_COUNT.match(text.translate(LOOKALIKES))
    if not found or int(found[2]) > 59:
        return None
    return int(found[1]) * 60 + int(found[2]), int(found[3])
