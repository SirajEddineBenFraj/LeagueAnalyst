"""Turns a draft and the history of past games into a readable verdict."""

from dataclasses import dataclass
from enum import StrEnum
from itertools import combinations
from statistics import median

from league_analyst.domain.draft import Draft, Role, Side, TeamDraft
from league_analyst.domain.draft_history import DraftHistory, Edge
from league_analyst.domain.logistic import LogisticModel

EVEN_DRAFT = 0.01
EVEN_MATCHUP = 0.005


class Evidence(StrEnum):
    """How many past games stand behind a report. Plenty of them still don't make it certain."""

    THIN = "thin"
    FAIR = "fair"
    SOLID = "solid"


@dataclass(frozen=True)
class ChampionScore:
    role: Role
    champion: str
    edge: Edge


@dataclass(frozen=True)
class SynergyScore:
    champions: tuple[str, str]
    edge: Edge


@dataclass(frozen=True)
class MatchupScore:
    """The edge is seen from the blue side."""

    role: Role
    blue: str
    red: str
    edge: Edge

    @property
    def favours(self) -> Side | None:
        if abs(self.edge.value) < EVEN_MATCHUP:
            return None
        return Side.BLUE if self.edge.value > 0 else Side.RED


@dataclass(frozen=True)
class TeamDraftScore:
    team: str
    champions: tuple[ChampionScore, ...]
    synergies: tuple[SynergyScore, ...]
    synergy_total: float


@dataclass(frozen=True)
class DraftReport:
    blue: TeamDraftScore
    red: TeamDraftScore
    matchups: tuple[MatchupScore, ...]
    blue_win_probability: float
    blue_draft_edge: float
    """Win probability the champions add for blue, on top of team strength and side."""
    evidence: Evidence

    @property
    def draft_winner(self) -> Side | None:
        if abs(self.blue_draft_edge) < EVEN_DRAFT:
            return None
        return Side.BLUE if self.blue_draft_edge > 0 else Side.RED

    def side(self, side: Side) -> TeamDraftScore:
        return self.blue if side is Side.BLUE else self.red


def evaluate_draft(draft: Draft, history: DraftHistory, model: LogisticModel) -> DraftReport:
    draft.require_complete()
    features = history.features(draft)
    probability = model.probability(features.as_row())
    blue, red = (_score_team(draft.side(side), history) for side in Side)
    return DraftReport(
        blue=blue,
        red=red,
        matchups=tuple(
            MatchupScore(
                role,
                draft.blue.picks[role],
                draft.red.picks[role],
                history.matchup(role, draft.blue.picks[role], draft.red.picks[role]),
            )
            for role in Role
        ),
        blue_win_probability=probability,
        blue_draft_edge=probability - model.probability(features.without_draft().as_row()),
        evidence=_evidence(blue, red),
    )


def _score_team(team: TeamDraft, history: DraftHistory) -> TeamDraftScore:
    synergies = (
        SynergyScore((first, second), history.synergy(first, second))
        for first, second in combinations(team.picks.values(), 2)
    )
    return TeamDraftScore(
        team=team.team,
        champions=tuple(
            ChampionScore(role, team.picks[role], history.champion(team.picks[role]))
            for role in Role
        ),
        synergies=tuple(sorted(synergies, key=lambda score: score.edge.value, reverse=True)),
        synergy_total=history.synergy_total(team),
    )


def _evidence(*teams: TeamDraftScore) -> Evidence:
    """Based on how often these champions and pairs were actually played."""
    fewest = min(score.edge.games for team in teams for score in team.champions)
    typical_pair = median(score.edge.games for team in teams for score in team.synergies)
    if fewest >= 100 and typical_pair >= 20:
        return Evidence.SOLID
    if fewest >= 30 and typical_pair >= 5:
        return Evidence.FAIR
    return Evidence.THIN
