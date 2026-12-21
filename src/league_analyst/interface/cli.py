"""Reviews League of Legends tournament VODs."""

import argparse
import logging
import sys
from collections.abc import Sequence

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
    return parser


def _team(text: str) -> TeamDraft:
    team, _, champions = text.partition(":")
    names = [name.strip() for name in champions.split(",")]
    if len(names) != len(Role):
        raise argparse.ArgumentTypeError("write it as Team:Top,Jungle,Mid,Bot,Support")
    return TeamDraft(team.strip(), dict(zip(Role, names, strict=True)))


def _fetch(workspace: Workspace, options: argparse.Namespace) -> None:
    for year in options.years:
        print(f"Saved {download_match_data(year, workspace.match_data)}")


def _fetch_vision(workspace: Workspace, options: argparse.Namespace) -> None:
    print(f"Saved {download_champion_icons(workspace.champions)} champion icons")
    download_minimap_detector(workspace.minimap_detector)
    print(f"Saved {workspace.minimap_detector}")


def _train(workspace: Workspace, options: argparse.Namespace) -> None:
    knowledge = workspace.train_draft_model()()
    workspace.draft_knowledge.save(knowledge)
    print(f"Draft model: {_describe_quality(knowledge.quality)}")


def _draft(workspace: Workspace, options: argparse.Namespace) -> None:
    knowledge = workspace.draft_knowledge.load()
    draft = Draft(options.blue, options.red)
    print(_describe_draft(evaluate_draft(draft, knowledge.history, knowledge.model)))


def _describe_quality(quality: ModelQuality) -> str:
    verdict = "better than" if quality.beats_baseline else "NO better than"
    return (
        f"{quality.accuracy:.1%} right on {quality.games} unseen games, "
        f"{verdict} always guessing the average "
        f"(log loss {quality.log_loss:.4f} against {quality.baseline_log_loss:.4f})"
    )


def _describe_draft(report: DraftReport) -> str:
    winner = report.draft_winner
    verdict = "Even draft" if winner is None else f"{report.side(winner).team} win the draft"
    lines = [
        f"{verdict}: {abs(report.blue_draft_edge):.1%} win probability "
        f"({report.confidence} confidence)",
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
