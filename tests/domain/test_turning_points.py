import pytest

from league_analyst.domain.draft import Side
from league_analyst.domain.turning_points import Stake, break_down, find_moments
from tests.domain.test_review import WIN, play

BLUE, RED = Side.BLUE, Side.RED


def test_events_close_together_are_one_moment() -> None:
    game = play(
        {
            100: ({"kills": 3, "gold": 2000}, {"kills": 1}),
            124: ({"towers": 1, "gold": 700}, {}),
            300: ({}, {"dragons": 1, "gold": 500}),
        }
    )
    first, second = find_moments(game.timeline, game.events, WIN)
    assert (first.kills, first.objectives) == ({BLUE: 3, RED: 1}, {BLUE: "1 tower", RED: ""})
    assert first.gained_by is BLUE
    assert first.stake is not None
    assert second.gained_by is RED
    assert second.stake is None


def test_the_breakdown_adds_up_to_the_whole_game() -> None:
    game = play({100: ({"kills": 2, "gold": 1500}, {}), 300: ({}, {"towers": 1, "gold": 900})})
    moments = find_moments(game.timeline, game.events, WIN)
    parts = break_down(game.timeline, moments, WIN)
    end = WIN.of(BLUE, game.timeline[-1])
    assert parts.start + parts.fights + parts.objectives + parts.farming == pytest.approx(end)
    assert parts.fights > 0 > parts.objectives


def test_an_even_fight_needs_even_odds_and_a_leader_needs_better_ones() -> None:
    assert Stake(0.5, 0.6, 0.4).needed(BLUE) == pytest.approx(0.5)
    ahead = Stake(before=0.9, if_blue_wins=0.94, if_red_wins=0.8)
    assert ahead.needed(BLUE) == pytest.approx(10 / 14)
    assert ahead.needed(BLUE) + ahead.needed(RED) == pytest.approx(1)
