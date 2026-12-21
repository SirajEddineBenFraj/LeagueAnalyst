"""An online draft: two seats, turns with a clock, and one series."""

import secrets
from dataclasses import dataclass, field

from league_analyst.domain.draft import Action, Side, draft_order
from league_analyst.domain.series import Series

SEATS = (0, 1)
"""The first and the second team of the series."""


class NotYourTurnError(ValueError):
    pass


@dataclass
class Room:
    series: Series
    seconds_per_turn: int = 30
    name: str = field(default_factory=lambda: secrets.token_urlsafe(6))
    keys: tuple[str, str] = field(
        default_factory=lambda: (secrets.token_urlsafe(16), secrets.token_urlsafe(16))
    )
    """Whoever has a seat's key drafts for that team. Everyone else watches."""
    joined: set[int] = field(default_factory=set)
    hovered: str | None = None
    deadline: float | None = None
    version: int = 0
    """Goes up with every change."""

    def seat_of(self, key: str) -> int | None:
        found = [seat for seat in SEATS if secrets.compare_digest(self.keys[seat], key)]
        return found[0] if found else None

    @property
    def turn(self) -> tuple[Action, Side, int] | None:
        """What is next, for which side, and in which seat. None when the draft is complete."""
        game = self.series.games[-1]
        if game.is_drafted or self.series.is_over:
            return None
        action, side = draft_order(game.first_pick)[len(game.champions)]
        return action, side, 0 if side is game.first_team_side else 1

    def join(self, seat: int, now: float) -> None:
        if seat in self.joined:
            return
        self.joined.add(seat)
        self._changed(now)

    def pick_first(self, side: Side, now: float) -> None:
        self.series = self.series.with_first_pick(side)
        self._changed(now)

    def hover(self, seat: int, champion: str) -> None:
        self._require_turn(seat)
        self.hovered = champion
        self.version += 1

    def lock(self, seat: int, champion: str, now: float) -> None:
        self._require_turn(seat)
        self.series = self.series.with_move(champion)
        self._changed(now)

    def finish_game(self, won_by_first_team: bool, now: float) -> None:
        self.series = self.series.with_result(won_by_first_team)
        self._changed(now)

    def tick(self, now: float) -> None:
        """Locks in the champion being shown when the time runs out. Without one, it waits."""
        if self.deadline is None or now < self.deadline or self.hovered is None:
            return
        try:
            self.series = self.series.with_move(self.hovered)
        except ValueError:
            self.hovered = None
            self.version += 1
            return
        self._changed(now)

    def _require_turn(self, seat: int) -> None:
        if len(self.joined) < len(SEATS):
            raise NotYourTurnError("Wait for the other team to join")
        if self.turn is None or self.turn[2] != seat:
            raise NotYourTurnError("It is not your turn")

    def _changed(self, now: float) -> None:
        self.hovered = None
        ready = self.turn and len(self.joined) == len(SEATS)
        self.deadline = now + self.seconds_per_turn if ready else None
        self.version += 1
