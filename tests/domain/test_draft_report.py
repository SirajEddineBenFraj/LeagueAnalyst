import pytest

from league_analyst.domain.draft import Side
from league_analyst.domain.draft_history import DraftHistory
from league_analyst.domain.draft_report import Confidence, evaluate_draft
from league_analyst.domain.logistic import LogisticModel
from tests.builders import draft, match

MODEL = LogisticModel(intercept=0.0, weights=(1.0, 4.0, 4.0, 4.0))


def test_an_unknown_draft_is_even_and_low_confidence() -> None:
    report = evaluate_draft(draft(), DraftHistory(), MODEL)
    assert report.blue_win_probability == pytest.approx(0.5)
    assert report.draft_winner is None
    assert report.confidence is Confidence.LOW


def test_the_draft_edge_leaves_out_team_strength() -> None:
    history = DraftHistory()
    history.ratings["Blue Team"] = 2.0
    report = evaluate_draft(draft(), history, MODEL)
    assert report.blue_win_probability > 0.85
    assert report.blue_draft_edge == pytest.approx(0)


def test_champions_that_keep_winning_win_the_draft() -> None:
    history = DraftHistory()
    for game in range(40):
        history.learn(match(game, blue_won=True))
    history.ratings.clear()
    report = evaluate_draft(draft(), history, MODEL)
    assert report.draft_winner is Side.BLUE
    assert report.confidence is Confidence.MEDIUM
    assert len(report.blue.synergies) == 10
    assert len(report.matchups) == 5
