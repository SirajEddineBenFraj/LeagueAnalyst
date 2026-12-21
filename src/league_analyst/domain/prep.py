"""Everything a team writes down itself: who it is, who it plays next, and its plays on the map."""

from dataclasses import dataclass, field
from datetime import date

from league_analyst.domain.draft import Role
from league_analyst.domain.series import LENGTHS

LONGEST_NAME = 80
LONGEST_NOTE = 20_000
MOST_ENTRIES = 200


@dataclass(frozen=True)
class Squad:
    """Your own team."""

    name: str
    players: dict[Role, str] = field(default_factory=dict)
    pools: dict[Role, tuple[str, ...]] = field(default_factory=dict)
    """Champions each player is ready to play on stage, the best first."""

    def __post_init__(self) -> None:
        _check(self.name, *self.players.values())
        if any(len(pool) > MOST_ENTRIES for pool in self.pools.values()):
            raise ValueError("A champion pool this large is not a pool")


@dataclass(frozen=True)
class Scrim:
    day: date
    ours: int
    theirs: int
    note: str = ""


@dataclass(frozen=True)
class Prep:
    """The preparation for one opponent."""

    opponent: str
    day: date | None = None
    best_of: int = 5
    done: tuple[str, ...] = ()
    """The steps that are finished."""
    bans: tuple[str, ...] = ()
    notes: str = ""
    scrims: tuple[Scrim, ...] = ()
    plan: str | None = None
    """The draft plan made for this match."""
    players: dict[Role, str] = field(default_factory=dict)
    """Their Riot IDs, for a team without professional games."""
    region: str = "EUW"

    def __post_init__(self) -> None:
        _check(self.opponent, self.region, *self.players.values())
        if self.best_of not in LENGTHS:
            raise ValueError("A match is a best of 1, 3 or 5")
        if len(self.notes) > LONGEST_NOTE or len(self.scrims) > MOST_ENTRIES:
            raise ValueError("These notes are too long to save")


@dataclass(frozen=True)
class Mark:
    """Something placed or drawn on the map. Places go from 0 to 1, from the top left corner."""

    kind: str
    """"champion", "ward", "text", "arrow" or "area"."""
    x: float
    y: float
    side: str = "blue"
    label: str = ""
    """A champion's name, or the text."""
    to: tuple[float, float] | None = None
    """Where an arrow ends, or how large an area is."""


@dataclass(frozen=True)
class Slide:
    title: str = ""
    marks: tuple[Mark, ...] = ()


@dataclass(frozen=True)
class Play:
    """A plan on the map, told in steps."""

    name: str
    slides: tuple[Slide, ...] = (Slide(),)
    opponent: str = ""

    def __post_init__(self) -> None:
        _check(self.name, self.opponent, *(slide.title for slide in self.slides))
        if not 1 <= len(self.slides) <= 30:
            raise ValueError("A play has 1 to 30 steps")
        if any(len(slide.marks) > MOST_ENTRIES for slide in self.slides):
            raise ValueError("There is too much on one step")


def _check(*names: str) -> None:
    if any(len(name) > LONGEST_NAME for name in names):
        raise ValueError(f"Names can have up to {LONGEST_NAME} letters")
