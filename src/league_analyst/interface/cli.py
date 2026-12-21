"""Reviews League of Legends tournament VODs."""

import argparse
import logging
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import replace
from pathlib import Path

from league_analyst.application.review_vod import ReviewRequest
from league_analyst.application.train import NotEnoughGamesError
from league_analyst.domain.draft import Draft, Role, Side, TeamDraft
from league_analyst.domain.draft_report import DraftReport, evaluate_draft
from league_analyst.domain.logistic import ModelQuality
from league_analyst.infrastructure.downloads import (
    DownloadError,
    download_champion_icons,
    download_match_data,
    download_minimap_detector,
)
from league_analyst.interface.workspace import Workspace


def main(arguments: Sequence[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    options = _parser().parse_args(arguments)
    try:
        options.run(Workspace(), options)
    except (DownloadError, NotEnoughGamesError, OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    return 0


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="league-analyst", description=__doc__)
    commands = parser.add_subparsers(required=True)

    fetch = commands.add_parser("fetch", help="download professional match data")
    fetch.add_argument("years", type=int, nargs="+", help="for example: 2025 2026")
    fetch.set_defaults(run=_fetch)

    vision = commands.add_parser(
        "fetch-vision", help="download champion icons and the minimap detector"
    )
    vision.set_defaults(run=_fetch_vision)

    train = commands.add_parser("train", help="learn from the downloaded match data")
    train.set_defaults(run=_train)

    draft = commands.add_parser("draft", help="compare two drafts")
    for side in Side:
        draft.add_argument(
            f"--{side}",
            required=True,
            type=_team,
            metavar="TEAM:TOP,JUNGLE,MID,BOT,SUPPORT",
        )
    draft.set_defaults(run=_draft)

    review = commands.add_parser("review", help="analyse a replay file or a tournament VOD")
    review.add_argument("game", type=Path, help="a .rofl replay, or a video")
    review.add_argument("--teams", nargs=2, metavar=("BLUE", "RED"), help="needed for videos")
    review.add_argument("--start", type=_seconds, default=0.0, help="where to begin, as H:MM:SS")
    review.add_argument("--end", type=_seconds, help="where to stop, as H:MM:SS")
    review.add_argument("--layout", default="worlds-2026", help="a file in layouts/")
    for side in Side:
        review.add_argument(
            f"--{side}",
            type=_champions,
            metavar="TOP,JUNGLE,MID,BOT,SUPPORT",
            help=f"the {side} champions, if the video doesn't show them clearly",
        )
    review.set_defaults(run=_review)

    dashboard = commands.add_parser("dashboard", help="open the dashboard in your browser")
    dashboard.set_defaults(run=_dashboard)
    return parser


def _team(text: str) -> TeamDraft:
    team, _, champions = text.partition(":")
    return TeamDraft(team.strip(), _champions(champions))


def _champions(text: str) -> dict[Role, str]:
    names = [name.strip() for name in text.split(",")]
    if len(names) != len(Role):
        raise argparse.ArgumentTypeError("name five champions: Top,Jungle,Mid,Bot,Support")
    return dict(zip(Role, names, strict=True))


def _seconds(text: str) -> float:
    total = 0.0
    for part in text.split(":"):
        total = total * 60 + float(part)
    return total


def _fetch(workspace: Workspace, options: argparse.Namespace) -> None:
    for year in options.years:
        print(f"Saved {download_match_data(year, workspace.match_data)}")


def _fetch_vision(workspace: Workspace, options: argparse.Namespace) -> None:
    print(f"Saved {download_champion_icons(workspace.champions)} champion icons")
    download_minimap_detector(workspace.minimap_detector)
    print(f"Saved {workspace.minimap_detector}")


def _train(workspace: Workspace, options: argparse.Namespace) -> None:
    knowledge = workspace.train_models()()
    workspace.knowledge.save(knowledge)
    print(f"Before the game: {_describe_quality(knowledge.draft_quality)}")
    print(f"During the game: {_describe_quality(knowledge.win_quality)}")


def _draft(workspace: Workspace, options: argparse.Namespace) -> None:
    knowledge = workspace.load_knowledge()
    rosters = knowledge.history.rosters
    draft = Draft(
        *(replace(team, players=rosters.get(team.team, {})) for team in (options.blue, options.red))
    )
    print(_describe_draft(evaluate_draft(draft, knowledge.history, knowledge.draft_model)))


def _review(workspace: Workspace, options: argparse.Namespace) -> None:
    if options.game.suffix.lower() == ".rofl":
        report = workspace.review_replay()(options.game)
    else:
        report = workspace.review_vod(options.layout)(_vod_request(options))
    workspace.report(options.game.stem).save(report)
    print(_describe_draft(report.draft))
    if report.note:
        print(report.note)
    for finding in report.findings:
        minutes, seconds = divmod(finding.clock, 60)
        team = report.draft.side(finding.side).team
        print(f"{minutes:02}:{seconds:02} {team}: {finding.title}")


def _vod_request(options: argparse.Namespace) -> ReviewRequest:
    if not options.teams:
        raise ValueError("A video needs the team names: --teams BLUE RED")
    if (options.blue is None) != (options.red is None):
        raise ValueError("Give both --blue and --red, or neither")
    picks = {Side.BLUE: options.blue, Side.RED: options.red} if options.blue else None
    teams = dict(zip(Side, options.teams, strict=True))
    return ReviewRequest(options.game.resolve(), teams, picks, options.start, options.end)


def _dashboard(workspace: Workspace, options: argparse.Namespace) -> None:
    page = Path(__file__).with_name("dashboard.py")
    subprocess.run([sys.executable, "-m", "streamlit", "run", page], check=True)


def _describe_quality(quality: ModelQuality) -> str:
    verdict = "better than" if quality.beats_baseline else "NO better than"
    return (
        f"{quality.accuracy:.1%} right on {quality.games} unseen cases, "
        f"{verdict} always guessing the average "
        f"(log loss {quality.log_loss:.4f} against {quality.baseline_log_loss:.4f})"
    )


def _describe_draft(report: DraftReport) -> str:
    winner = report.draft_winner
    verdict = "Even draft" if winner is None else f"{report.side(winner).team} win the draft"
    lines = [
        f"{verdict}: {abs(report.blue_draft_edge):.1%} win probability "
        f"({report.evidence} evidence)",
        f"{report.blue.team} win {report.blue_win_probability:.0%} including team strength",
    ]
    for side in Side:
        team = report.side(side)
        best = team.synergies[0]
        lines.append(
            f"{team.team}: synergy {team.synergy_total:+.1%}, "
            f"best pair {' + '.join(best.champions)} ({best.edge.games} games)"
        )
    return "\n".join(lines)
