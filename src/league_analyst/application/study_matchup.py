"""Collects the best games of a matchup, won from both sides, and studies them."""

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from typing import Protocol

from league_analyst.domain.draft import Role, Side
from league_analyst.domain.events import join
from league_analyst.domain.jungle import (
    ClearStudy,
    JungleGame,
    explain_clear,
    study_clears,
)
from league_analyst.domain.matchup import LaneGame, Numbers, Study, count_up, lessons, study
from league_analyst.domain.pro_games import LaneLead, ProGame
from league_analyst.domain.vod import Pause, Vod

GAMES_PER_RESULT = 4
"""Wins, and losses."""
MOST_TRIES = 14
BEST_LEAGUES = ("WLDs", "MSI", "EWC", "FST", "LCK", "LEC", "LCS", "LTA", "LCP")


class Lanes(Protocol):
    def lane(self, side: Side, role: Role) -> LaneGame: ...

    def jungle(self, side: Side) -> JungleGame: ...

    @property
    def pauses(self) -> tuple[Pause, ...]: ...


class LaneSource(Protocol):
    def open(self, game: ProGame) -> Lanes | None:
        """None when nobody shares this game's timeline."""
        ...

    def videos(self, pauses: Mapping[str, tuple[Pause, ...]]) -> Mapping[str, Vod]:
        """The broadcasts of these games. One question for all of them, because it is slow."""
        ...


class RankedGames(Protocol):
    def find(self, role: Role, me: str, them: str) -> Iterator[ProGame]:
        """The best ranked games of a matchup. Empty when they can't be searched."""
        ...


@dataclass(frozen=True)
class Pointer:
    """A moment worth watching."""

    clock: int
    text: str
    good: bool | None
    """For me. None when it is neither."""
    video_second: float | None = None


@dataclass(frozen=True)
class MatchupGame:
    game_id: str
    league: str
    played_at: datetime
    teams: tuple[str, str]
    """Mine, then theirs."""
    partners: tuple[str, str] | None
    """The other half of both bottom lanes."""
    lane: LaneGame
    jungle: JungleGame | None
    why: tuple[str, ...]
    vod: Vod | None
    pointers: tuple[Pointer, ...]


@dataclass(frozen=True)
class Matchup:
    role: Role
    me: str
    them: str
    numbers: Numbers
    games: tuple[MatchupGame, ...]
    study: Study
    clears: ClearStudy | None
    lessons: tuple[str, ...]


class StudyMatchup:
    def __init__(
        self, library: Sequence[ProGame], source: LaneSource, ranked: RankedGames | None = None
    ) -> None:
        self._library = library
        self._source = source
        self._ranked = ranked

    def __call__(self, role: Role, me: str, them: str) -> Iterator[Matchup]:
        """Yields a fuller answer after every game, because games take time to arrive."""
        found = [(game, side) for game in self._library if (side := _side_of(game, role, me, them))]
        numbers = count_up([(game.winner is side, _lead(game, side, role)) for game, side in found])
        games: list[MatchupGame] = []
        pauses: dict[str, tuple[Pause, ...]] = {}

        def answer() -> Matchup:
            watched = study([game.lane for game in games])
            return Matchup(
                role=role,
                me=me,
                them=them,
                numbers=numbers,
                games=tuple(games),
                study=watched,
                clears=study_clears([game.jungle for game in games if game.jungle]),
                lessons=lessons(numbers, watched, me, them),
            )

        yield answer()
        for game, side in self._candidates(found, role, me, them):
            wins = sum(game.lane.won for game in games)
            enough = wins if game.winner is side else len(games) - wins
            if enough >= GAMES_PER_RESULT:
                continue
            if lanes := self._source.open(game):
                games.append(read_game(game, side, role, lanes))
                pauses[game.game_id] = lanes.pauses
                yield answer()
        videos = self._source.videos(pauses)
        games = [with_video(game, videos.get(game.game_id)) for game in games]
        yield answer()

    def _candidates(
        self, found: list[tuple[ProGame, Side]], role: Role, me: str, them: str
    ) -> Iterator[tuple[ProGame, Side]]:
        """This season first, because timers change. Then the best leagues, then the newest."""

        season = max((game.played_at.year for game in self._library), default=0)

        def quality(entry: tuple[ProGame, Side]) -> tuple[bool, bool, float]:
            game, _ = entry
            old, small = game.played_at.year < season, game.league not in BEST_LEAGUES
            return old, small, -game.played_at.timestamp()

        shared = sorted((entry for entry in found if entry[0].has_timeline), key=quality)
        wins = [entry for entry in shared if entry[0].winner is entry[1]]
        losses = [entry for entry in shared if entry[0].winner is not entry[1]]
        for pair in range(MOST_TRIES // 2):
            yield from wins[pair : pair + 1]
            yield from losses[pair : pair + 1]
        if self._ranked and min(len(wins), len(losses)) < 2:
            for game in self._ranked.find(role, me, them):
                if side := _side_of(game, role, me, them):
                    yield game, side


def _side_of(game: ProGame, role: Role, me: str, them: str) -> Side | None:
    for side in Side:
        mine, theirs = game.draft.side(side).picks, game.draft.side(side.opponent).picks
        if mine.get(role) == me and theirs.get(role) == them:
            return side
    return None


def _lead(game: ProGame, side: Side, role: Role) -> LaneLead | None:
    """My lead, while the game stores blue's."""
    lead = game.lanes.get(role)
    if lead is None or side is Side.BLUE:
        return lead
    gold, cs, xp = ((-early, -late) for early, late in (lead.gold, lead.cs, lead.xp))
    return LaneLead(gold, cs, xp)


def with_video(game: MatchupGame, vod: Vod | None) -> MatchupGame:
    if vod is None:
        return game
    pointers = tuple(replace(p, video_second=vod.second_of(p.clock)) for p in game.pointers)
    return replace(game, vod=vod, pointers=pointers)


def read_game(game: ProGame, side: Side, role: Role, lanes: Lanes) -> MatchupGame:
    lane = lanes.lane(side, role)
    jungle = lanes.jungle(side) if role is Role.JUNGLE else None
    mine, theirs = game.draft.side(side), game.draft.side(side.opponent)
    other = {Role.BOT: Role.SUPPORT, Role.SUPPORT: Role.BOT}.get(role)
    return MatchupGame(
        game_id=game.game_id,
        league=game.league,
        played_at=game.played_at,
        teams=(mine.team, theirs.team),
        partners=(mine.picks[other], theirs.picks[other]) if other else None,
        lane=lane,
        jungle=jungle,
        why=explain_clear(jungle) if jungle else (),
        vod=None,
        pointers=tuple(_pointers(lane, jungle)),
    )


def _pointers(lane: LaneGame, jungle: JungleGame | None) -> list[Pointer]:
    me, them = lane.me, lane.them
    marks: list[tuple[int | None, str, bool | None]] = [(60, "First minutes", None)]
    for level in (2, 6):
        mine, theirs = me.levels.get(level), them.levels.get(level)
        if mine and theirs and mine != theirs:
            first = me if mine <= theirs else them
            text = f"{first.champion} reaches level {level} first, by {abs(mine - theirs)} seconds"
            marks.append((min(mine, theirs), text, first is me))
    for kill in lane.kills if jungle is None else ():
        victim = them if kill.mine else me
        by = join(kill.killers) or "a tower"
        marks.append((kill.clock, f"{victim.champion} dies to {by}", kill.mine))
    for laner in (me, them):
        marks.append((laner.first_reset, f"{laner.champion} is back from the first reset", None))
        if laner.items:
            text = f"{laner.champion} finishes a first item"
            marks.append((laner.items[0].clock, text, laner is me))
    for move in jungle.moves if jungle else ():
        why = f". Why: {join(move.reasons)}" if move.reasons else ""
        marks.append((move.clock, f"{move.what}{why}", move.success))
    return [
        Pointer(at, text, good)
        for at, text, good in sorted((m for m in marks if m[0]), key=lambda mark: mark[0] or 0)
        if at
    ]
