"""A finished professional game, as the models learn from it."""

from dataclasses import dataclass
from datetime import datetime

from league_analyst.domain.draft import Draft, Side


@dataclass(frozen=True)
class Checkpoint:
    """The gold lead at a given minute, blue minus red."""

    minute: int
    gold_lead: float


@dataclass(frozen=True)
class Match:
    game_id: str
    played_at: datetime
    draft: Draft
    blue_won: bool
    checkpoints: tuple[Checkpoint, ...] = ()
    first_pick: Side = Side.BLUE
    moves: tuple[str, ...] = ()
    """All twenty bans and picks in draft order. Empty when the source doesn't know them."""
    minutes: float | None = None
