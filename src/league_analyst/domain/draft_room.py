"""Follows a draft live: the win chance after every ban and pick, and the best next moves."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from itertools import permutations

from league_analyst.domain.draft import Action, Draft, Role, Side, TeamDraft, draft_order
from league_analyst.domain.draft_habits import DraftHabits, Guess
from league_analyst.domain.draft_history import DraftHistory
from league_analyst.domain.draft_timing import DraftTiming, TimingHistory
from league_analyst.domain.logistic import LogisticModel

SUGGESTIONS = 6


@dataclass(frozen=True)
class Move:
    action: Action
    side: Side
    champion: str


@dataclass(frozen=True)
class Teams:
    names: dict[Side, str]
    players: dict[Side, dict[Role, str]] = field(default_factory=dict)
    first_pick: Side = Side.BLUE
    unavailable: tuple[str, ...] = ()
    """Champions used earlier in a fearless series."""


@dataclass(frozen=True)
class Step:
    move: Move | None
    """None before the first ban."""
    blue_chance: float
    change: float
    """For the team that moved."""


@dataclass(frozen=True)
class Suggestion:
    champion: str
    role: Role
    gain: float
    games: int
    """Games on this champion: by our player for a pick, by theirs for a ban."""


@dataclass(frozen=True)
class DraftView:
    draft: Draft
    steps: tuple[Step, ...]
    next_action: Action | None
    next_side: Side | None
    suggestions: tuple[Suggestion, ...]
    likely: tuple[Guess, ...] = ()
    """What this team will probably do, which is not always what it should do."""
    timing: DraftTiming | None = None
    """Only for finished drafts, and only when one side clearly gets better with time."""


class DraftRoom:
    def __init__(
        self,
        history: DraftHistory,
        model: LogisticModel,
        habits: DraftHabits | None = None,
        timing: TimingHistory | None = None,
    ) -> None:
        self._history = history
        self._model = model
        self._habits = habits or DraftHabits()
        self._timing = timing or TimingHistory()

    def view(self, teams: Teams, champions: Sequence[str]) -> DraftView:
        """`champions` are the bans and picks so far, in draft order."""
        order = draft_order(teams.first_pick)
        if len(champions) > len(order):
            raise ValueError(f"A draft has {len(order)} bans and picks")
        used = [*teams.unavailable, *champions]
        if len(set(used)) != len(used):
            raise ValueError("Every champion can only be banned or picked once")
        moves = [
            Move(action, side, champion)
            for (action, side), champion in zip(order, champions, strict=False)
        ]
        steps = [Step(None, self._chance(teams, []), 0.0)]
        for count, move in enumerate(moves, start=1):
            chance = self._chance(teams, moves[:count])
            change = chance - steps[-1].blue_chance
            steps.append(Step(move, chance, change if move.side is Side.BLUE else -change))
        action, side = order[len(moves)] if len(moves) < len(order) else (None, None)
        draft = self._draft(teams, moves)
        return DraftView(
            draft=draft,
            steps=tuple(steps),
            next_action=action,
            next_side=side,
            suggestions=self._suggest(teams, moves, action, side) if action and side else (),
            likely=self._habits.guess(draft, side, action, used) if action and side else (),
            timing=None if action else self._timing.judge(draft),
        )

    def _suggest(
        self, teams: Teams, moves: list[Move], action: Action, side: Side
    ) -> tuple[Suggestion, ...]:
        """Tries every champion that is left. For a ban, that is one the other team might pick."""
        now = self._chance(teams, moves)
        picker = side if action is Action.PICK else side.opponent
        lineup = self._draft(teams, moves).side(picker)
        taken = {*teams.unavailable, *(move.champion for move in moves)}
        best: dict[str, Suggestion] = {}
        for role in lineup.open_roles:
            player = lineup.players.get(role)
            likely = self._history.likely_picks(role, player, taken)
            # Picks nobody makes in this role are not worth testing.
            for champion in sorted(likely, key=likely.__getitem__, reverse=True)[:25]:
                if champion in best:
                    continue
                gain = self._chance(teams, [*moves, Move(action, side, champion)]) - now
                best[champion] = Suggestion(
                    champion,
                    role,
                    gain if side is Side.BLUE else -gain,
                    self._history.games_on(player, champion),
                )
        ranked = sorted(best.values(), key=lambda option: option.gain, reverse=True)
        return tuple(ranked[:SUGGESTIONS])

    def _chance(self, teams: Teams, moves: Sequence[Move]) -> float:
        taken = {*teams.unavailable, *(move.champion for move in moves)}
        features = self._history.features(self._draft(teams, moves), taken)
        return self._model.probability(features.as_row())

    def _draft(self, teams: Teams, moves: Iterable[Move]) -> Draft:
        lineups = {}
        for side in Side:
            picked = [m.champion for m in moves if m.action is Action.PICK and m.side is side]
            lineup = TeamDraft(teams.names[side], {}, teams.players.get(side, {}))
            lineups[side] = replace(lineup, picks=self._assign_roles(picked))
        return Draft(lineups[Side.BLUE], lineups[Side.RED])

    def _assign_roles(self, champions: Sequence[str]) -> dict[Role, str]:
        """Teams don't announce roles, so this takes the split that is most common for these."""

        def share(role: Role, champion: str) -> float:
            games = {
                r: popular[champion].games
                for r, popular in self._history.popularity.items()
                if champion in popular
            }
            return games.get(role, 0) / (sum(games.values()) or 1)

        best = max(
            permutations(Role, len(champions)),
            key=lambda roles: sum(share(r, c) for r, c in zip(roles, champions, strict=True)),
        )
        return dict(
            sorted(zip(best, champions, strict=True), key=lambda item: list(Role).index(item[0]))
        )
