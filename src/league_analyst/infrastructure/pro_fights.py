"""Collects professional games from the wiki, and finds the fights in them."""

import time
from collections.abc import Iterator, Sequence
from concurrent.futures import ProcessPoolExecutor
from itertools import repeat
from pathlib import Path
from typing import Any

from league_analyst.application.learn_fights import PastFight
from league_analyst.domain.draft import Side
from league_analyst.domain.fight_check import standoff_at
from league_analyst.domain.fights import find_fights
from league_analyst.domain.pro_games import ProGame
from league_analyst.domain.stats import Armory
from league_analyst.infrastructure.leaguepedia import Leaguepedia, LeaguepediaError
from league_analyst.infrastructure.riot_timeline import read_timeline

type Json = dict[str, Any]

GAMES_PER_QUESTION = 3
WORKERS = 4
MOST_FAILURES = 5


class ProFights:
    def __init__(self, wiki: Leaguepedia, games: Sequence[ProGame], armory: Armory) -> None:
        self._wiki = wiki
        self._armory = armory
        shared = [game for game in games if game.has_timeline]
        self._games = sorted(shared, key=lambda game: game.played_at)

    def collect(self, count: int) -> Iterator[int]:
        """Gets the newest games that are not here yet. Yields how many are left."""
        newest = [game.game_id for game in self._games[max(0, len(self._games) - count) :]]
        missing = [name for name in reversed(newest) if not self._wiki.has_match(name)]
        failures = 0
        for start in range(0, len(missing), GAMES_PER_QUESTION):
            yield len(missing) - start
            try:
                self._wiki.collect(*missing[start : start + GAMES_PER_QUESTION])
            except LeaguepediaError:
                failures += 1
                if failures > MOST_FAILURES:
                    raise
                time.sleep(20)

    def fights(self) -> Iterator[PastFight]:
        here = [game.game_id for game in self._games if self._wiki.has_match(game.game_id)]
        with ProcessPoolExecutor(WORKERS) as pool:
            work = pool.map(
                _read_saved, repeat(self._wiki.folder), here, repeat(self._armory), chunksize=20
            )
            for found in work:
                yield from found


def _read_saved(folder: Path, game_id: str, armory: Armory) -> list[PastFight]:
    saved = Leaguepedia(folder).match(game_id)
    return read_fights(*saved, armory) if saved else []


def read_fights(match: Json, timeline_data: Json, armory: Armory) -> list[PastFight]:
    """Every fight with a winner, and how things stood at the last reading before it."""
    timeline, events = read_timeline(match, timeline_data, str)
    readings = [snapshot for snapshot in timeline if snapshot.is_reading]
    found = []
    for fight in find_fights(events):
        start = fight.before.clock
        known = [reading for reading in readings if reading.clock <= start]
        if known and known[-1].clock >= 120 and fight.winner:
            later = start - known[-1].clock
            found.append(
                PastFight(standoff_at(known[-1], armory), later, fight.winner is Side.BLUE)
            )
    return found
