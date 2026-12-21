from pathlib import Path

import pytest

from league_analyst.application.report import Recording, build_report
from league_analyst.application.train import Knowledge
from league_analyst.domain.draft import Draft, Role, Side, TeamDraft
from league_analyst.domain.draft_history import DraftHistory
from league_analyst.domain.logistic import LogisticModel, ModelQuality
from league_analyst.domain.players import Benchmarks, PlayerResult, Stat
from league_analyst.infrastructure.champions import ChampionCatalog
from league_analyst.infrastructure.riot_timeline import read_timeline
from tests.riot_samples import CHAMPIONS, riot_match, riot_timeline

QUALITY = ModelQuality(1, 1.0, 0.1, 0.7)
LEVELS = {
    Stat.CS: (4.0, 8.0, 12.0),
    Stat.GOLD: (300.0, 400.0, 500.0),
    Stat.DAMAGE: (300.0, 600.0, 900.0),
    Stat.VISION: (0.5, 1.0, 2.0),
    Stat.DEATHS: (0.0, 0.1, 0.4),
}
KNOWLEDGE = Knowledge(
    DraftHistory(),
    LogisticModel(0, (1,) * 7),
    QUALITY,
    LogisticModel(0, (0.74,)),
    QUALITY,
    Benchmarks(dict.fromkeys(Role, LEVELS)),
)


def recording(with_timeline: bool) -> Recording:
    results = tuple(
        PlayerResult(
            f"Player {n}",
            Side.BLUE if n < 5 else Side.RED,
            list(Role)[n % 5],
            champion,
            won=n < 5,
            kills=0,
            deaths=0,
            assists=0,
            per_minute={
                Stat.CS: 5.0,
                Stat.GOLD: 400.0,
                Stat.DAMAGE: 600.0,
                Stat.VISION: 1.0,
                Stat.DEATHS: 0.1,
            },
        )
        for n, champion in enumerate(CHAMPIONS)
    )
    draft = Draft(
        *(TeamDraft(side, {p.role: p.champion for p in results if p.side is side}) for side in Side)
    )
    if not with_timeline:
        return Recording(draft, results=results, note="No key")
    names = ChampionCatalog({c: c for c in CHAMPIONS}, Path()).display_name
    timeline, events = read_timeline(riot_match(), riot_timeline(), names)
    return Recording(draft, timeline, events, results)


def test_a_replay_without_a_timeline_still_compares_players() -> None:
    report = build_report(recording(with_timeline=False), KNOWLEDGE)
    assert (report.winner, report.note, report.breakdown) == (Side.BLUE, "No key", None)
    weakest = report.players[0].comparisons[0]
    assert (weakest.stat, weakest.typical) == (Stat.CS, 8.0)
    assert weakest.percentile == pytest.approx(0.125)
    assert "professionals get 8.0" in report.players[0].advice[0]
    assert report.players[0].impact is None


def test_impact_goes_to_everyone_in_the_kill_and_adds_up() -> None:
    report = build_report(recording(with_timeline=True), KNOWLEDGE)
    impact = {player.result.champion: player.impact or 0 for player in report.players}
    assert impact["Vi"] == pytest.approx(impact["Gnar"])
    assert impact["Vi"] > 0
    assert sum(impact.values()) == pytest.approx(0)
    (death,) = report.players[7].deaths
    assert death.alone
    assert death.place == "mid lane"
    assert death.cost == pytest.approx(-impact["MonkeyKing"])


def test_the_kill_and_baron_are_one_turning_point() -> None:
    report = build_report(recording(with_timeline=True), KNOWLEDGE)
    first, second = report.moments
    assert first.objectives[Side.BLUE] == "1 baron"
    assert first.gained_by is Side.BLUE
    assert second.objectives[Side.RED] == "1 tower"
    assert [entry.killer for entry in report.log] == ["Vi", "Vi", None]
