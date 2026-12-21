"""A finished professional game, as the models learn from it."""

from dataclasses import dataclass
from datetime import datetime

from league_analyst.domain.draft import Draft


@dataclass(frozen=True)
class Checkpoint:
    """The state of a game at a given minute. Leads are blue minus red."""

    minute: int
    gold_lead: float
    kill_lead: float


@dataclass(frozen=True)
class Match:
    game_id: str
    played_at: datetime
    draft: Draft
    blue_won: bool
    checkpoints: tuple[Checkpoint, ...] = ()
