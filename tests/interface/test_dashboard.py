import json
from dataclasses import replace
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

import league_analyst.interface.dashboard as dashboard
from league_analyst.application.review_vod import GameReport
from league_analyst.application.train import TrainModels
from league_analyst.domain.draft import Role, Side
from league_analyst.domain.draft_history import DraftHistory
from league_analyst.domain.draft_report import evaluate_draft
from league_analyst.domain.logistic import LogisticModel
from league_analyst.domain.review import Finding, Verdict
from league_analyst.domain.timeline import Snapshot, TeamState
from league_analyst.infrastructure.sklearn_fitter import SklearnFitter
from league_analyst.interface.dashboard import costliest
from league_analyst.interface.player import player_html
from league_analyst.interface.workspace import Workspace
from tests.application.test_train import FakeHistory
from tests.builders import draft, simulated_season, team

PAGE = Path(dashboard.__file__)


def finding(clock: int, swing: float, side: Side = Side.BLUE) -> Finding:
    verdict = Verdict.QUESTIONABLE if swing < 0 else Verdict.GOOD
    return Finding(clock, clock + 40, side, verdict, f"At {clock}", "Because.", "Do this.", swing)


@pytest.fixture
def report() -> GameReport:
    state = TeamState(gold=30_000, kills=5, towers=2, dragons=1)
    model = LogisticModel(0.0, (1.0, 1.0, 1.0, 1.0))
    picks = draft(team("Blue <script>"), team("Red Team", "R"))
    return GameReport(
        video="missing.mp4",
        draft=evaluate_draft(picks, DraftHistory(), model),
        timeline=tuple(Snapshot(40 + s, s, state, state) for s in range(0, 600, 2)),
        blue_win_probability=(0.5,) * 300,
        findings=(finding(100, -0.2), finding(300, 0.1)),
    )


@pytest.fixture
def workspace(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Workspace:
    monkeypatch.chdir(tmp_path)
    return Workspace()


def test_explains_what_to_do_when_there_is_nothing_yet(workspace: Workspace) -> None:
    page = AppTest.from_file(str(PAGE)).run()
    assert not page.exception
    assert "No reviews yet" in page.info[0].value


def test_shows_a_review(workspace: Workspace, report: GameReport) -> None:
    workspace.report("final").save(report)
    page = AppTest.from_file(str(PAGE)).run()
    assert not page.exception
    assert page.title[0].value == "Blue <script> vs Red Team"
    assert "no longer at missing.mp4" in page.warning[0].value
    assert any("At 100" in text.value for text in page.markdown)


def test_a_report_from_another_version_is_explained(workspace: Workspace) -> None:
    (workspace.root / "reports").mkdir()
    (workspace.root / "reports" / "old.json").write_text('{"video": "old.mp4"}')
    page = AppTest.from_file(str(PAGE)).run()
    assert not page.exception
    assert "Review it again" in page.error[0].value


def test_draft_lab_scores_ten_champions(workspace: Workspace) -> None:
    workspace.knowledge.save(TrainModels(FakeHistory(simulated_season(400)), SklearnFitter())())
    page = AppTest.from_function(_draft_page).run()
    for side, champion in ((Side.BLUE, 0), (Side.RED, 1)):
        for role in Role:
            page.selectbox(key=f"{side}-{role}").select(f"{role}-{champion}")
    page.run()
    assert not page.exception
    assert page.metric[0].label == "Draft winner"
    page.selectbox(key="red-top").select("top-0").run()
    assert "only be picked once" in page.error[0].value


def _draft_page() -> None:
    from league_analyst.interface.dashboard import draft_page

    draft_page()


def test_team_names_cannot_break_out_of_the_player(report: GameReport) -> None:
    html = player_html(report, None)
    assert "Blue <script>" not in html
    line = next(line for line in html.splitlines() if line.startswith("const data = "))
    data = json.loads(line.removeprefix("const data = ").removesuffix(";"))
    assert data["teams"]["blue"] == "Blue <script>"
    assert len(data["timeline"]) == 300


def test_lessons_are_the_costliest_and_do_not_repeat(report: GameReport) -> None:
    findings = [
        finding(100, -0.2),
        finding(130, -0.1),
        finding(400, -0.3),
        finding(700, 0.2),
        finding(900, -0.5, Side.RED),
    ]
    chosen = costliest(replace(report, findings=tuple(findings)).findings, Side.BLUE)
    assert [lesson.clock for lesson in chosen] == [400, 100]
