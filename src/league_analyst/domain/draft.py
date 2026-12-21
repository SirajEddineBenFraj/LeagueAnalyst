"""Who picked what."""

from collections.abc import Mapping
from dataclasses import dataclass, field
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


class Action(StrEnum):
    BAN = "ban"
    PICK = "pick"


@dataclass(frozen=True)
class TeamDraft:
    """A team's picks so far. Roles that are still open are missing."""

    team: str
    picks: Mapping[Role, str]
    players: Mapping[Role, str] = field(default_factory=dict)

    @property
    def open_roles(self) -> tuple[Role, ...]:
        return tuple(role for role in Role if role not in self.picks)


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

    def require_complete(self) -> None:
        for team in (self.blue, self.red):
            if team.open_roles:
                raise ValueError(f"{team.team} needs one champion for each of the five roles")


# Tournament draft: True is the team that picks first.
DRAFT_ORDER: tuple[tuple[Action, bool], ...] = (
    *((Action.BAN, first) for first in (True, False, True, False, True, False)),
    *((Action.PICK, first) for first in (True, False, False, True, True, False)),
    *((Action.BAN, first) for first in (False, True, False, True)),
    *((Action.PICK, first) for first in (False, True, True, False)),
)


def draft_order(first_pick: Side) -> tuple[tuple[Action, Side], ...]:
    return tuple(
        (action, first_pick if first else first_pick.opponent) for action, first in DRAFT_ORDER
    )
