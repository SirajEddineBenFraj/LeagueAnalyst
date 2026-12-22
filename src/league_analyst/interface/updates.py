"""Everything the app needs to be up to date, from inside the app and one step at a time."""

from collections.abc import Iterator
from datetime import date, datetime

from league_analyst.infrastructure.downloads import (
    NotPublishedError,
    RefusedError,
    download_champion_icons,
    download_match_data,
    latest_patch,
)
from league_analyst.interface.workspace import Workspace

FIGHT_GAMES = 900


def update(workspace: Workspace, today: date, *, games: bool = True) -> Iterator[str]:
    """Says what it is about to do. `games=False` learns from the match files that are there."""
    refused: RefusedError | None = None
    if games:
        for year in (today.year - 1, today.year):
            file = workspace.match_data / f"{year}.csv"
            # A file saved after its year ended has every game of that year.
            if file.is_file() and datetime.fromtimestamp(file.stat().st_mtime).year > year:
                continue
            yield f"Downloading the games of {year}"
            try:
                download_match_data(year, workspace.match_data)
            except NotPublishedError:
                if not any(workspace.match_data.glob("*.csv")):
                    raise
            except RefusedError as error:
                refused = error
    yield "Looking for a new patch"
    if not workspace.has_champions() or workspace.catalog().patch != latest_patch():
        yield "Getting the champions and items of the new patch"
        download_champion_icons(workspace.champions)
    # Only now, because a new patch does not depend on Google.
    if refused:
        raise refused
    yield from learn(workspace)


def learn_fights(workspace: Workspace, games: int) -> Iterator[str]:
    """New games come from Leaguepedia at a gentle pace, about two each second."""
    for left in workspace.pro_fights().collect(games):
        yield f"Collecting fights from {left} more games"
    yield "Learning which fights are won"
    workspace.fights.save(workspace.learn_fights()())


def learn(workspace: Workspace) -> Iterator[str]:
    yield "Learning from every game, which takes about a minute"
    workspace.knowledge.save(workspace.train_models()())
    yield "Filling the library of professional games"
    workspace.pro_library().save(workspace.match_history().pro_games())
