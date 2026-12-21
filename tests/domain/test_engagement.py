from dataclasses import replace

import pytest

from league_analyst.domain.draft import Side
from league_analyst.domain.engagement import (
    Fighter,
    FightJudge,
    FightKnowledge,
    Standoff,
    assess,
    equip,
    features,
    find_spot,
    share_of,
)
from league_analyst.domain.events import Event, EventKind
from league_analyst.domain.fight_check import check_fights
from league_analyst.domain.items import Item
from league_analyst.domain.logistic import LogisticModel, ModelQuality
from league_analyst.domain.minimap import Position
from league_analyst.domain.stats import Armory, BaseStats
from league_analyst.domain.timeline import PlayerState, Snapshot, TeamState

MODEL = LogisticModel(0, (0.6, 0.2, 0.1, 0.7, 0.4))
QUALITY = ModelQuality(900, 0.68, 0.59, 0.69)
KNOWLEDGE = FightKnowledge(MODEL, QUALITY, LogisticModel(0, (0.2, 0.1)), QUALITY)
TANK, ROBE, ROD = 1, 2, 3
ITEMS = {
    TANK: Item(TANK, "Plate", 3000, armor=100),
    ROBE: Item(ROBE, "Robe", 3000, magic_resist=100),
    ROD: Item(ROD, "Rod", 3000, magic=400),
}
BASE = BaseStats((600, 100), (30, 4), (30, 2), (60, 3))
ARMORY = Armory(dict.fromkeys("ABXY", BASE), ITEMS)
JUDGE = FightJudge(KNOWLEDGE, ARMORY)


def fighter(name: str, side: Side, x: float, y: float, health: float = 1.0) -> Fighter:
    return Fighter(name, side, 9, health, x, y)


def standoff(*fighters: Fighter) -> Standoff:
    return Standoff(1200, fighters)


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
    assert features(EVEN, (0.5, 0.5)) == pytest.approx((0, 0, 0, 0, 0))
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


def snapshot(clock: int, *, reading: bool, plates: int = 0) -> Snapshot:
    names = [("A", Side.BLUE, 0.48), ("B", Side.BLUE, 0.49), ("X", Side.RED, 0.52)]
    owned = {Side.BLUE: (TANK,) * plates, Side.RED: ()}
    players = tuple(PlayerState(n, s, 9, 5000, 100, 0, 0, 0, items=owned[s]) for n, s, _ in names)
    return Snapshot(
        video_second=clock + 1000,
        clock=clock,
        blue=TeamState(20_000, 0, 0, 0),
        red=TeamState(20_000, 0, 0, 0),
        positions=tuple(Position(n, s, x, 0.5) for n, s, x in names),
        players=players,
        is_reading=reading,
    )


def kills(clock: int, side: Side, count: int = 2) -> list[Event]:
    before, after = snapshot(clock, reading=False), snapshot(clock + 5, reading=False)
    return [Event(EventKind.KILL, side, 1, before, after) for _ in range(count)]


def test_judges_a_fight_by_what_was_known_before_it() -> None:
    timeline = [snapshot(0, reading=True), snapshot(600, reading=True, plates=2)]
    (check,) = check_fights(timeline, kills(610, Side.RED), JUDGE)
    assert check.chances[Side.BLUE] > 0.8
    assert check.lessons[Side.BLUE] == "The right fight to take, so look at how it was played"
    assert check.lessons[Side.RED] == "It worked, but fights like this are usually lost"
    assert check.engagements[Side.BLUE].verdict == "Take it"
    assert len(check.fighters) == 3


def test_exact_items_decide_between_equal_teams() -> None:
    mage = replace(EVEN.fighters[2], items=(ROD,))
    others = EVEN.fighters[1], EVEN.fighters[3]
    chances = {}
    for item in (TANK, ROBE):
        fighters = (replace(EVEN.fighters[0], items=(item,)), mage, *others)
        ready = standoff(*(equip(fighter, ARMORY) for fighter in fighters))
        assert ready.item_lead == 0
        engagement = assess(Side.BLUE, ready, MODEL)
        assert engagement is not None
        chances[item] = engagement.chance
    # The enemy deals magic damage, so the same gold is worth more in magic resistance.
    assert chances[ROBE] > chances[TANK]


def test_the_dead_only_count_for_their_items_and_levels() -> None:
    dead = replace(fighter("D", Side.BLUE, 0.5, 0.5, health=0), value=3000)
    ready = standoff(*EVEN.fighters, dead)
    assert (ready.item_lead, ready.level_lead, len(ready.alive)) == (3000, 9, 4)
    engagement = assess(Side.BLUE, ready, MODEL)
    assert engagement is not None
    assert "D" not in [arrival.champion for arrival in engagement.arrivals]


def test_a_teleport_brings_someone_from_across_the_map() -> None:
    far = fighter("Top", Side.BLUE, 0.1, 0.1)
    walking = assess(Side.BLUE, standoff(*EVEN.fighters, far), MODEL)
    ready = assess(Side.BLUE, standoff(*EVEN.fighters, replace(far, teleports=True)), MODEL)
    assert walking is not None
    assert ready is not None
    assert ready.chance > walking.chance
    option = next(option for option in ready.options if option.champion == "Top")
    assert (option.what, option.seconds) == ("Wait for Top's teleport", 7)


def test_old_positions_are_not_used() -> None:
    timeline = [snapshot(600, reading=True), snapshot(640, reading=False)]
    (check,) = check_fights(timeline, kills(650, Side.BLUE), JUDGE)
    assert check.engagements == {}
    assert check.chances[Side.BLUE] == pytest.approx(0.711, abs=0.001)
    assert check_fights(timeline, kills(650, Side.BLUE, count=1), JUDGE) == ()
    assert check_fights([], kills(650, Side.BLUE), JUDGE) == ()
