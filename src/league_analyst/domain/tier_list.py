"""A tier list somebody makes themselves."""

from dataclasses import dataclass
from enum import StrEnum

MOST_ROWS = 12
LONGEST_NAME = 60


class Kind(StrEnum):
    CHAMPIONS = "champions"
    ITEMS = "items"
    DUOS = "duos"


@dataclass(frozen=True)
class Row:
    name: str
    entries: tuple[tuple[str, ...], ...] = ()
    """Names from best to worst. A duo is two champions."""


@dataclass(frozen=True)
class TierList:
    name: str
    kind: Kind
    rows: tuple[Row, ...]

    def __post_init__(self) -> None:
        if not 1 <= len(self.rows) <= MOST_ROWS:
            raise ValueError(f"A tier list has 1 to {MOST_ROWS} tiers")
        if any(len(name) > LONGEST_NAME for name in (self.name, *(row.name for row in self.rows))):
            raise ValueError(f"Names can have up to {LONGEST_NAME} letters")
        size = 2 if self.kind is Kind.DUOS else 1
        entries = [entry for row in self.rows for entry in row.entries]
        if any(len(entry) != size for entry in entries):
            raise ValueError("Duos need two champions, and everything else stands alone")
        if len({frozenset(entry) for entry in entries}) != len(entries):
            raise ValueError("Everything can only be in one tier")
