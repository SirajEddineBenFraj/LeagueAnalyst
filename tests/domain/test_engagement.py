from dataclasses import replace

import pytest

from league_analyst.domain.draft import Side
from league_analyst.domain.engagement import (
    Fighter,
    FightKnowledge,
    Standoff,
    assess,
    features,
    find_spot,
    share_of,
)
from league_analyst.domain.events import Event, EventKind
from league_analyst.domain.fight_check import check_fights
from league_analyst.domain.logistic import LogisticModel, ModelQuality
from league_analyst.domain.minimap import Position
from league_analyst.domain.timeline import PlayerState, Snapshot, TeamState

MODEL = LogisticModel(0, (0.6, 0.2, 0.1, 0.4))
QUALITY = ModelQuality(900, 0.68, 0.59, 0.69)
KNOWLEDGE = FightKnowledge(MODEL, QUALITY, LogisticModel(0, (0.2, 0.1)), QUALITY)


def fighter(name: str, side: Side, x: float, y: float, health: float = 1.0) -> Fighter:
    return Fighter(name, side, 9, health, x, y)


def standoff(*fighters: Fighter, gold: int = 0) -> Standoff:
    return Standoff(1200, gold, 0, fighters)


EVEN = standoff(
    fighter("A", Side.BLUE, 0.48, 0.5),
    fighter("B", Side.BLUE, 0.49, 0.51),
    fighter("X", Side.RED, 0.52, 0.5),
    fighter("Y", Side.RED, 0.51, 0.49),
)


def test_the_fight_is_where_both_teams_are() -> None:
    lonely = fighter("Far", Side.BLUE, 0.1, 0.1)
    assert find_spot((*EVEN.fighters, lonely)) == pytest.approx((0.5, 0.5))
    assert find_spot([lonely, fighter("X", Side.RED, 0.9, 0.9)]) is None
    assert find_spot([]) is None


def test_arriving_takes_time() -> None:
    assert share_of(fighter("A", Side.BLUE, 0.5, 0.6), (0.5, 0.5)) == 1
    assert share_of(fighter("A", Side.BLUE, 0.5, 0.8), (0.5, 0.5)) == pytest.approx(0.5)
    assert share_of(fighter("A", Side.BLUE, 0.5, 1.0), (0.5, 0.5)) == 0


def test_an_even_fight_is_even_from_both_sides() -> None:
    assert features(EVEN, (0.5, 0.5)) == pytest.approx((0, 0, 0, 0))
    for side in Side:
        engagement = assess(side, EVEN, MODEL)
        assert engagement is not None
        assert (engagement.chance, engagement.verdict) == (pytest.approx(0.5), "Coin flip")


def test_says_who_to_wait_for_and_who_should_heal() -> None:
    late = fighter("Late", Side.BLUE, 0.5, 0.9)
    hurt = replace(EVEN.fighters[0], health=0.3)
    engagement = assess(Side.BLUE, standoff(hurt, *EVEN.fighters[1:], late), MODEL)
    assert engagement is not None
    best, second, *_ = engagement.options
    assert (best.what, best.champion) == ("Wait for Late", "Late")
    assert best.seconds == pytest.approx(12, abs=1)
    assert "Let A heal first, from 30% health" in second.what
    assert best.chance == pytest.approx(engagement.chance + best.gain)
    assert engagement.ceiling > best.chance


def test_waiting_can_help_the_enemy_more() -> None:
    coming = fighter("Coming", Side.RED, 0.5, 0.9)
    engagement = assess(Side.BLUE, standoff(*EVEN.fighters, coming), MODEL)
    assert engagement is not None
    option = next(option for option in engagement.options if option.champion == "Coming")
    assert "Start before Coming arrives" in option.what
    assert option.chance < engagement.chance


def snapshot(clock: int, *, reading: bool, gold: int = 0, deaths: int = 0) -> Snapshot:
    names = [("A", Side.BLUE, 0.48), ("B", Side.BLUE, 0.49), ("X", Side.RED, 0.52)]
    players = tuple(PlayerState(n, s, 9, 5000, 100, 0, 0, 0) for n, s, _ in names)
    return Snapshot(
        video_second=clock + 1000,
        clock=clock,
        blue=TeamState(20_000 + gold, deaths, 0, 0),
        red=TeamState(20_000, 0, 0, 0),
        positions=tuple(Position(n, s, x, 0.5) for n, s, x in names),
        players=players,
        is_reading=reading,
    )


def kills(clock: int, side: Side, count: int = 2) -> list[Event]:
    before, after = snapshot(clock, reading=False), snapshot(clock + 5, reading=False)
    return [Event(EventKind.KILL, side, 1, before, after) for _ in range(count)]


def test_judges_a_fight_by_what_was_known_before_it() -> None:
    timeline = [snapshot(0, reading=True), snapshot(600, reading=True, gold=9000)]
    (check,) = check_fights(timeline, kills(610, Side.RED), KNOWLEDGE)
    assert check.chances[Side.BLUE] > 0.8
    assert check.lessons[Side.BLUE] == "The right fight to take, so look at how it was played"
    assert check.lessons[Side.RED] == "It worked, but fights like this are usually lost"
    assert check.engagements[Side.BLUE].verdict == "Take it"
    assert len(check.fighters) == 3


def test_old_positions_are_not_used() -> None:
    timeline = [snapshot(600, reading=True), snapshot(640, reading=False)]
    (check,) = check_fights(timeline, kills(650, Side.BLUE), KNOWLEDGE)
    assert check.engagements == {}
    assert check.chances[Side.BLUE] == pytest.approx(0.711, abs=0.001)
    assert check_fights(timeline, kills(650, Side.BLUE, count=1), KNOWLEDGE) == ()
    assert check_fights([], kills(650, Side.BLUE), KNOWLEDGE) == ()
