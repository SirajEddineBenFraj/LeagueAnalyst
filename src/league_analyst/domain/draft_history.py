"""What past games say about teams, players, champions, pairs and lane matchups.

Champions are credited only for wins their team was not already expected to get. Without that,
any champion favoured by the best teams would look strong.
"""

import math
from collections import defaultdict
from collections.abc import Collection
from dataclasses import dataclass, field, fields, replace
from functools import cached_property
from itertools import combinations

from league_analyst.domain.draft import Draft, Role, Side, TeamDraft
from league_analyst.domain.logistic import sigmoid
from league_analyst.domain.match import Match

# Games of "no effect" mixed into every estimate, so that a 2-0 record is not read as a 100% one.
CHAMPION_PRIOR_GAMES = 200
PAIR_PRIOR_GAMES = 200
# Champions change with every patch. On 2025-2026 games, letting a result lose half its weight
# after 1,000 games predicted better than remembering everything, or forgetting faster.
CHAMPION_HALF_LIFE = 1000
TEAM_RATING_STEP = 0.18
PLAYER_RATING_STEP = 0.1
PLAYER_RATING_SCALE = 0.35
# How far a win was already expected, from the two ratings together.
TEAM_SHARE, PLAYER_SHARE = 0.45, 0.2
# A player's own habits outweigh what is popular after about this many games.
HABIT_GAMES = 10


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


@dataclass
class Form:
    """A record that forgets. `weight` is how many recent games it is worth."""

    games: int = 0
    weight: float = 0.0
    surplus: float = 0.0
    updated: int = 0

    def add(self, surplus: float, now: int) -> None:
        fade = self._fade(now)
        self.games += 1
        self.weight = self.weight * fade + 1
        self.surplus = self.surplus * fade + surplus
        self.updated = now

    def edge(self, now: int) -> float:
        fade = self._fade(now)
        return self.surplus * fade / (self.weight * fade + CHAMPION_PRIOR_GAMES)

    def presence(self, now: int) -> float:
        return self.weight * self._fade(now)

    def _fade(self, now: int) -> float:
        return float(0.5 ** ((now - self.updated) / CHAMPION_HALF_LIFE))


@dataclass(frozen=True)
class Edge:
    """Win rate above or below expectation: +0.03 is three extra wins per 100 games."""

    value: float
    games: int


@dataclass(frozen=True)
class DraftFeatures:
    """Blue minus red. The first four are who is playing, and the last three are the draft.

    A player's experience with the champion they picked is left out on purpose: on 4,220 unseen
    professional games it added nothing beyond how experienced the player is overall.
    """

    teams: float
    players: float
    seasoned: float
    depth: float
    champions: float
    synergy: float
    matchups: float

    def as_row(self) -> tuple[float, ...]:
        return tuple(getattr(self, column.name) for column in fields(self))

    def without_draft(self) -> "DraftFeatures":
        return replace(self, champions=0.0, synergy=0.0, matchups=0.0)


@dataclass(frozen=True)
class Seniority:
    """How much a player has played, on scales that flatten out."""

    seasoned: float
    """Games in total."""
    depth: float
    """Games on the champions they usually play."""

    @classmethod
    def of(cls, games: Collection[int]) -> "Seniority":
        total = sum(games)
        if not total:
            return cls(0.0, 0.0)
        return cls(math.log1p(total), sum(n * math.log1p(n) for n in games) / total)


@dataclass(frozen=True)
class Pool:
    """What a player might pick in a role, and how much each of those picks is worth."""

    weights: dict[str, float]
    edges: dict[str, float]

    @cached_property
    def _sums(self) -> tuple[float, float]:
        weights = math.fsum(self.weights.values())
        return weights, math.fsum(w * self.edges[c] for c, w in self.weights.items())

    def expected(self, taken: Collection[str]) -> float:
        """The average edge of the pick, when some champions are gone."""
        weights, worth = self._sums
        gone = [champion for champion in taken if champion in self.weights]
        left = weights - math.fsum(self.weights[champion] for champion in gone)
        if left <= 1e-9:
            return 0.0
        lost = math.fsum(self.weights[champion] * self.edges[champion] for champion in gone)
        return (worth - lost) / left


def _pair(first: str, second: str) -> str:
    return "|".join(sorted((first, second)))


@dataclass
class DraftHistory:
    """Grows game by game, so a game is only ever judged on what happened before it."""

    ratings: dict[str, float] = field(default_factory=lambda: defaultdict(float))
    player_ratings: dict[str, float] = field(default_factory=lambda: defaultdict(float))
    champions: dict[str, Form] = field(default_factory=lambda: defaultdict(Form))
    pairs: dict[str, Record] = field(default_factory=lambda: defaultdict(Record))
    matchups: dict[str, Record] = field(default_factory=lambda: defaultdict(Record))
    experience: dict[str, dict[str, int]] = field(default_factory=lambda: defaultdict(dict))
    """Games by player, then champion."""
    popularity: dict[Role, dict[str, Form]] = field(default_factory=lambda: defaultdict(dict))
    rosters: dict[str, dict[Role, str]] = field(default_factory=dict)
    """The players each team fielded last."""
    games: int = 0

    def __post_init__(self) -> None:
        # The draft room asks for the same few players a hundred times for each answer.
        self._pools: dict[tuple[Role, str | None], Pool] = {}

    def learn(self, match: Match) -> None:
        self._pools.clear()
        draft, won = match.draft, float(match.blue_won)
        team_lead, player_lead = self._team_lead(draft), self._player_lead(draft)
        surprise = won - sigmoid(TEAM_SHARE * team_lead + PLAYER_SHARE * player_lead)
        team_step = TEAM_RATING_STEP * (won - sigmoid(team_lead))
        player_step = PLAYER_RATING_STEP * (won - sigmoid(PLAYER_RATING_SCALE * player_lead))
        self.games += 1
        for side, sign in ((Side.BLUE, 1), (Side.RED, -1)):
            team = draft.side(side)
            self.ratings[team.team] += sign * team_step
            for role, champion in team.picks.items():
                self.champions[champion].add(sign * surprise, self.games)
                self.popularity[role].setdefault(champion, Form()).add(0.0, self.games)
            for role, player in team.players.items():
                self.player_ratings[player] += sign * player_step
                played = self.experience[player]
                played[team.picks[role]] = played.get(team.picks[role], 0) + 1
            for first, second in combinations(team.picks.values(), 2):
                self.pairs[_pair(first, second)].add(sign * surprise)
            if team.players:
                self.rosters[team.team] = dict(team.players)
        for role in Role:
            blue, red = draft.blue.picks[role], draft.red.picks[role]
            self.matchups[f"{role}|{blue}|{red}"].add(surprise)
            self.matchups[f"{role}|{red}|{blue}"].add(-surprise)

    def champion(self, champion: str) -> Edge:
        form = self.champions.get(champion, Form())
        return Edge(form.edge(self.games), form.games)

    def games_on(self, player: str | None, champion: str) -> int:
        return self.experience.get(player or "", {}).get(champion, 0)

    def synergy(self, first: str, second: str) -> Edge:
        """How much better two champions do together than each does alone."""
        alone = self.champion(first).value + self.champion(second).value
        return self._beyond(self.pairs.get(_pair(first, second), Record()), alone)

    def matchup(self, role: Role, champion: str, opponent: str) -> Edge:
        """How much better a champion does into this opponent than both records suggest."""
        alone = self.champion(champion).value - self.champion(opponent).value
        return self._beyond(self.matchups.get(f"{role}|{champion}|{opponent}", Record()), alone)

    def features(self, draft: Draft, taken: Collection[str] = ()) -> DraftFeatures:
        """Open roles count as what that player would probably pick from what is left.

        That is how a ban changes the outlook: it takes a likely pick away.
        """
        gone = {*taken, *draft.blue.picks.values(), *draft.red.picks.values()}
        blue, red = self._players(draft.blue), self._players(draft.red)
        return DraftFeatures(
            teams=self._team_lead(draft),
            players=self._player_lead(draft),
            seasoned=sum(p.seasoned for p in blue) - sum(p.seasoned for p in red),
            depth=sum(p.depth for p in blue) - sum(p.depth for p in red),
            champions=self._champion_total(draft.blue, gone)
            - self._champion_total(draft.red, gone),
            synergy=self.synergy_total(draft.blue) - self.synergy_total(draft.red),
            matchups=sum(
                self.matchup(role, draft.blue.picks[role], draft.red.picks[role]).value
                for role in Role
                if role in draft.blue.picks and role in draft.red.picks
            ),
        )

    def synergy_total(self, team: TeamDraft) -> float:
        return math.fsum(self.synergy(a, b).value for a, b in combinations(team.picks.values(), 2))

    def likely_picks(
        self, role: Role, player: str | None, taken: Collection[str]
    ) -> dict[str, float]:
        """How likely this player is to pick each champion that is left. Adds up to 1."""
        weights = self._pool(role, player).weights
        left = {champion: weight for champion, weight in weights.items() if champion not in taken}
        everything = sum(left.values()) or 1.0
        return {champion: weight / everything for champion, weight in left.items()}

    def _pool(self, role: Role, player: str | None) -> Pool:
        if (role, player) not in self._pools:
            popular = {
                champion: form.presence(self.games)
                for champion, form in self.popularity.get(role, {}).items()
            }
            total = sum(popular.values()) or 1.0
            played = self.experience.get(player or "", {})
            self._pools[role, player] = Pool(
                {
                    champion: played.get(champion, 0) + HABIT_GAMES * presence / total
                    for champion, presence in popular.items()
                },
                {champion: self.champion(champion).value for champion in popular},
            )
        return self._pools[role, player]

    def _champion_total(self, team: TeamDraft, taken: Collection[str]) -> float:
        picked = math.fsum(self.champion(champion).value for champion in team.picks.values())
        expected = math.fsum(
            self._pool(role, team.players.get(role)).expected(taken) for role in team.open_roles
        )
        return picked + expected

    def _players(self, team: TeamDraft) -> list[Seniority]:
        return [Seniority.of(self.experience.get(p, {}).values()) for p in team.players.values()]

    def _team_lead(self, draft: Draft) -> float:
        return self.ratings.get(draft.blue.team, 0.0) - self.ratings.get(draft.red.team, 0.0)

    def _player_lead(self, draft: Draft) -> float:
        return math.fsum(
            self.player_ratings.get(player, 0.0) for player in draft.blue.players.values()
        ) - math.fsum(self.player_ratings.get(player, 0.0) for player in draft.red.players.values())

    @staticmethod
    def _beyond(record: Record, alone: float) -> Edge:
        surplus = record.surplus - record.games * alone
        return Edge(surplus / (record.games + PAIR_PRIOR_GAMES), record.games)
