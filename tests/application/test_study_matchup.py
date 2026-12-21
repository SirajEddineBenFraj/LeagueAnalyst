from collections.abc import Iterator, Mapping
from dataclasses import replace

from league_analyst.application.study_matchup import GAMES_PER_RESULT, StudyMatchup
from league_analyst.domain.draft import Draft, Role, Side
from league_analyst.domain.jungle import JungleGame
from league_analyst.domain.matchup import LaneGame
from league_analyst.domain.pro_games import LaneLead, ProGame
from league_analyst.domain.vod import Pause, Vod
from tests.builders import team
from tests.domain.test_matchup import jungle_game, lane
from tests.domain.test_pro_games import game


class Lanes:
    pauses = (Pause(100, 50),)

    def __init__(self, game: ProGame) -> None:
        self._game = game

    def lane(self, side: Side, role: Role) -> LaneGame:
        return replace(lane(won=self._game.winner is side), side=side, role=role)

    def jungle(self, side: Side) -> JungleGame:
        return replace(jungle_game(), side=side)


class Source:
    def __init__(self) -> None:
        self.opened: list[str] = []

    def open(self, game: ProGame) -> Lanes | None:
        self.opened.append(game.game_id)
        return None if game.game_id.endswith("broken") else Lanes(game)

    def videos(self, pauses: Mapping[str, tuple[Pause, ...]]) -> Mapping[str, Vod]:
        first = next(iter(pauses), None)
        return {first: Vod("video", None, 1000, True, pauses[first])} if first else {}


class Ranked:
    def find(self, role: Role, me: str, them: str) -> Iterator[ProGame]:
        yield replace(game(5), game_id="KR_1", league="Challenger")


def official(number: int, winner: Side, league: str = "LCK", end: str = "") -> ProGame:
    lead = LaneLead((100, 1200), (2, 4), (0, 0))
    found = replace(game(number, winner=winner), game_id=f"LOLTMNT_{number}{end}", league=league)
    return replace(found, lanes={Role.TOP: lead})


def test_watches_wins_and_losses_from_the_best_leagues() -> None:
    library = [
        *(official(n, Side.BLUE) for n in range(6)),
        *(official(n, Side.RED) for n in range(6, 12)),
        official(12, Side.BLUE, "Small league"),
        replace(game(13), game_id="13057-13057_game_1"),
        official(14, Side.BLUE, end="broken"),
    ]
    source = Source()
    *_, result = StudyMatchup(library, source)(Role.TOP, "B-top", "R-top")
    assert (result.numbers.games, result.numbers.won) == (15, 9)
    assert result.study.won == GAMES_PER_RESULT
    assert len(result.games) == 2 * GAMES_PER_RESULT
    assert "LOLTMNT_12" not in source.opened
    assert result.clears is None


def test_reads_the_matchup_from_the_other_side_too() -> None:
    library = [official(1, Side.BLUE)]
    *_, result = StudyMatchup(library, Source())(Role.TOP, "R-top", "B-top")
    assert result.numbers.won == 0
    assert result.numbers.gold == (-100, -1200)
    assert result.games[0].teams == ("Red Team", "Blue Team")


def test_moments_point_into_the_broadcast() -> None:
    library = [official(1, Side.BLUE)]
    *_, result = StudyMatchup(library, Source())(Role.JUNGLE, "B-jungle", "R-jungle")
    (watched,) = result.games
    gank = next(p for p in watched.pointers if "Killed Jax" in p.text)
    assert gank.video_second == 1000 + 200 + 50
    assert result.clears is not None
    assert watched.why


def test_answers_at_once_and_then_adds_games() -> None:
    library = [official(1, Side.BLUE), official(2, Side.RED)]
    answers = list(StudyMatchup(library, Source())(Role.BOT, "B-bot", "R-bot"))
    assert [len(answer.games) for answer in answers] == [0, 1, 2, 2]
    assert answers[-1].games[0].partners == ("B-support", "R-support")


def test_looks_at_challenger_when_professionals_have_no_games() -> None:
    *_, result = StudyMatchup([], Source(), Ranked())(Role.TOP, "B-top", "R-top")
    assert [found.league for found in result.games] == ["Challenger"]
    other = Draft(team("Other", "X"), team("Red Team", "R"))
    *_, nothing = StudyMatchup([game(1, other)], Source())(Role.TOP, "B-top", "R-top")
    assert nothing.games == ()
