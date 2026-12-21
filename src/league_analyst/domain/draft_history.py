"""What past games say about teams, champions, pairs and lane matchups.

Champions are credited only for wins their team was not already expected to get. Without that,
any champion favoured by the best teams would look strong.
"""

import math
from collections import defaultdict
from dataclasses import dataclass, field
from itertools import combinations

from league_analyst.domain.draft import Draft, Role, Side, TeamDraft
from league_analyst.domain.logistic import sigmoid
from league_analyst.domain.match import Match

# Games of "no effect" mixed into every estimate, so that a 2-0 record is not read as a 100% one.
# Smaller numbers predict no better on 2025-2026 games, but show edges that are too large.
CHAMPION_PRIOR_GAMES = 300
PAIR_PRIOR_GAMES = 200
RATING_STEP = 0.18


@dataclass
class Record:
    games: int = 0
    surplus: float = 0.0
    """Wins above expectation, added up over all games."""

    def add(self, surplus: float) -> None:
        self.games += 1
        self.surplus += surplus

    def edge(self, prior_games: int) -> float:
        return self.surplus / (self.games + prior_games)


@dataclass(frozen=True)
class Edge:
    """Win rate above or below expectation: +0.03 is three extra wins per 100 games."""

    value: float
    games: int


@dataclass(frozen=True)
class DraftFeatures:
    """Blue minus red."""

    rating: float
    champions: float
    synergy: float
    matchups: float

    def as_row(self) -> tuple[float, float, float, float]:
        return (self.rating, self.champions, self.synergy, self.matchups)

    def without_draft(self) -> "DraftFeatures":
        return DraftFeatures(self.rating, 0.0, 0.0, 0.0)


def _pair(first: str, second: str) -> str:
    return "|".join(sorted((first, second)))


@dataclass
class DraftHistory:
    """Grows game by game, so a game is only ever judged on what happened before it."""

    ratings: dict[str, float] = field(default_factory=lambda: defaultdict(float))
    champions: dict[str, Record] = field(default_factory=lambda: defaultdict(Record))
    pairs: dict[str, Record] = field(default_factory=lambda: defaultdict(Record))
    matchups: dict[str, Record] = field(default_factory=lambda: defaultdict(Record))

    def learn(self, match: Match) -> None:
        draft = match.draft
        expected = sigmoid(self._rating_lead(draft))
        surprise = float(match.blue_won) - expected
        self.ratings[draft.blue.team] += RATING_STEP * surprise
        self.ratings[draft.red.team] -= RATING_STEP * surprise
        for side, surplus in ((Side.BLUE, surprise), (Side.RED, -surprise)):
            picks = draft.side(side).picks
            for champion in picks.values():
                self.champions[champion].add(surplus)
            for first, second in combinations(picks.values(), 2):
                self.pairs[_pair(first, second)].add(surplus)
        for role in Role:
            blue, red = draft.blue.picks[role], draft.red.picks[role]
            self.matchups[f"{role}|{blue}|{red}"].add(surprise)
            self.matchups[f"{role}|{red}|{blue}"].add(-surprise)

    def champion(self, champion: str) -> Edge:
        record = self.champions.get(champion, Record())
        return Edge(record.edge(CHAMPION_PRIOR_GAMES), record.games)

    def synergy(self, first: str, second: str) -> Edge:
        """How much better two champions do together than each does alone."""
        alone = self.champion(first).value + self.champion(second).value
        return self._beyond(self.pairs.get(_pair(first, second), Record()), alone)

    def matchup(self, role: Role, champion: str, opponent: str) -> Edge:
        """How much better a champion does into this opponent than both records suggest."""
        alone = self.champion(champion).value - self.champion(opponent).value
        return self._beyond(self.matchups.get(f"{role}|{champion}|{opponent}", Record()), alone)

    def features(self, draft: Draft) -> DraftFeatures:
        return DraftFeatures(
            rating=self._rating_lead(draft),
            champions=self._champion_total(draft.blue) - self._champion_total(draft.red),
            synergy=self.synergy_total(draft.blue) - self.synergy_total(draft.red),
            matchups=sum(
                self.matchup(role, draft.blue.picks[role], draft.red.picks[role]).value
                for role in Role
            ),
        )

    def synergy_total(self, team: TeamDraft) -> float:
        return math.fsum(self.synergy(a, b).value for a, b in combinations(team.picks.values(), 2))

    def _champion_total(self, team: TeamDraft) -> float:
        return math.fsum(self.champion(champion).value for champion in team.picks.values())

    def _rating_lead(self, draft: Draft) -> float:
        return self.ratings.get(draft.blue.team, 0.0) - self.ratings.get(draft.red.team, 0.0)

    @staticmethod
    def _beyond(record: Record, alone: float) -> Edge:
        surplus = record.surplus - record.games * alone
        return Edge(surplus / (record.games + PAIR_PRIOR_GAMES), record.games)
