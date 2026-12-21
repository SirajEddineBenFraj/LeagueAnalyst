from dataclasses import replace

import pytest

from league_analyst.domain.draft import Action, Side, draft_order
from league_analyst.domain.room import NotYourTurnError, Room
from league_analyst.domain.series import Series, SeriesGame, Team

TEAMS = (Team("Us"), Team("Them"))
NAMES = [f"C{n}" for n in range(100)]


def drafted(first: int = 0) -> tuple[str, ...]:
    return tuple(NAMES[first : first + len(draft_order(Side.BLUE))])


def test_fearless_takes_away_picks_and_gives_back_bans() -> None:
    series = Series("Plan", TEAMS, games=(SeriesGame(drafted()), SeriesGame()))
    moves = zip(draft_order(Side.BLUE), drafted(), strict=True)
    picks = {champion for (action, _), champion in moves if action is Action.PICK}
    assert set(series.used_before(1)) == picks
    assert len(picks) == 10
    banned = next(champion for champion in drafted() if champion not in picks)
    assert series.with_move(banned).games[1].champions == (banned,)
    with pytest.raises(ValueError, match="gone"):
        series.with_move(picks.pop())
    assert replace(series, fearless=False).used_before(1) == ()


def test_a_series_ends_when_it_is_decided() -> None:
    series = Series("Plan", TEAMS, best_of=3, games=(SeriesGame(drafted()),))
    series = series.with_result(won_by_first_team=True)
    assert series.games[1].first_team_side is Side.RED
    second = replace(series.games[1], champions=drafted(20))
    series = replace(series, games=(series.games[0], second)).with_result(won_by_first_team=True)
    assert (series.score, series.is_over, len(series.games)) == ((2, 0), True, 2)


def test_refuses_impossible_series() -> None:
    with pytest.raises(ValueError, match="best of"):
        Series("Plan", TEAMS, best_of=4)
    with pytest.raises(ValueError, match="1 games"):
        Series("Plan", TEAMS, best_of=1, games=(SeriesGame(), SeriesGame()))
    with pytest.raises(ValueError, match="draft first"):
        Series("Plan", TEAMS).with_result(won_by_first_team=True)
    with pytest.raises(ValueError, match="finished"):
        Series("Plan", TEAMS, games=(SeriesGame(drafted()),)).with_move("New")


def ready_room() -> Room:
    room = Room(Series("Scrim", TEAMS), seconds_per_turn=30)
    room.join(0, now=0)
    room.join(1, now=0)
    return room


def test_teams_take_turns() -> None:
    room = Room(Series("Scrim", TEAMS))
    with pytest.raises(NotYourTurnError, match="Wait"):
        room.lock(0, "C1", now=0)
    room = ready_room()
    assert room.turn == (Action.BAN, Side.BLUE, 0)
    with pytest.raises(NotYourTurnError, match="not your turn"):
        room.lock(1, "C1", now=0)
    room.lock(0, "C1", now=5)
    assert room.turn == (Action.BAN, Side.RED, 1)
    assert room.deadline == 35


def test_the_clock_locks_in_what_is_shown() -> None:
    room = ready_room()
    room.tick(now=31)
    assert room.series.games[0].champions == ()
    room.hover(0, "C1")
    room.tick(now=29)
    assert room.series.games[0].champions == ()
    room.tick(now=31)
    assert room.series.games[0].champions == ("C1",)
    room.hover(1, "C1")
    room.tick(now=999)
    assert room.hovered is None
    assert len(room.series.games[0].champions) == 1


def test_only_the_right_key_gives_a_seat() -> None:
    room = ready_room()
    assert [room.seat_of(key) for key in (*room.keys, "guess", "")] == [0, 1, None, None]
    assert room.keys[0] != room.keys[1]


def test_sides_swap_after_a_game() -> None:
    room = ready_room()
    for champion in drafted():
        assert room.turn is not None
        room.lock(room.turn[2], champion, now=0)
    assert room.turn is None
    assert room.deadline is None
    room.finish_game(won_by_first_team=False, now=10)
    assert room.turn == (Action.BAN, Side.BLUE, 1)


def test_red_can_pick_first() -> None:
    room = ready_room()
    room.pick_first(Side.RED, now=0)
    assert room.turn == (Action.BAN, Side.RED, 1)
    with pytest.raises(NotYourTurnError):
        room.lock(0, "C1", now=1)
    room.lock(1, "C1", now=1)
    assert room.turn == (Action.BAN, Side.BLUE, 0)
    with pytest.raises(ValueError, match="already started"):
        room.pick_first(Side.BLUE, now=1)
