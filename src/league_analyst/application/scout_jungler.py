"""Watches a team's jungler in its latest games: where the first clear goes, and what follows."""

from collections.abc import Iterator, Sequence
from dataclasses import dataclass

from league_analyst.application.study_matchup import (
    LaneSource,
    MatchupGame,
    read_game,
    with_video,
)
from league_analyst.domain.draft import Role, Side
from league_analyst.domain.jungle import ClearStudy, study_clears
from league_analyst.domain.pro_games import ProGame
from league_analyst.domain.vod import Pause

GAMES = 8


@dataclass(frozen=True)
class JunglerScout:
    games: tuple[MatchupGame, ...]
    clears: ClearStudy | None


class ScoutJungler:
    def __init__(self, library: Sequence[ProGame], source: LaneSource) -> None:
        self._library = library
        self._source = source

    def __call__(self, team: str) -> Iterator[JunglerScout]:
        """Yields a fuller answer after every game."""
        played = [
            (game, side)
            for game in self._library
            if game.has_timeline
            for side in Side
            if game.draft.side(side).team == team
        ]
        played.sort(key=lambda entry: entry[0].played_at, reverse=True)
        games: list[MatchupGame] = []
        pauses: dict[str, tuple[Pause, ...]] = {}

        def answer() -> JunglerScout:
            clears = [game.jungle for game in games if game.jungle]
            return JunglerScout(tuple(games), study_clears(clears))

        for game, side in played[:GAMES]:
            if lanes := self._source.open(game):
                games.append(read_game(game, side, Role.JUNGLE, lanes))
                pauses[game.game_id] = lanes.pauses
                yield answer()
        videos = self._source.videos(pauses)
        games = [with_video(game, videos.get(game.game_id)) for game in games]
        yield answer()
