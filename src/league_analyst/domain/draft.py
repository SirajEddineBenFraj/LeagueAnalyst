"""Who picked what."""

from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum


class Side(StrEnum):
    BLUE = "blue"
    RED = "red"

    @property
    def opponent(self) -> "Side":
        return Side.RED if self is Side.BLUE else Side.BLUE


class Role(StrEnum):
    TOP = "top"
    JUNGLE = "jungle"
    MID = "mid"
    BOT = "bot"
    SUPPORT = "support"


@dataclass(frozen=True)
class TeamDraft:
    team: str
    picks: Mapping[Role, str]

    def __post_init__(self) -> None:
        if set(self.picks) != set(Role):
            raise ValueError(f"{self.team} needs one champion for each of the five roles")


@dataclass(frozen=True)
class Draft:
    blue: TeamDraft
    red: TeamDraft

    def __post_init__(self) -> None:
        champions = [*self.blue.picks.values(), *self.red.picks.values()]
        if len(set(champions)) != len(champions):
            raise ValueError("A champion can only be picked once per game")

    def side(self, side: Side) -> TeamDraft:
        return self.blue if side is Side.BLUE else self.red
