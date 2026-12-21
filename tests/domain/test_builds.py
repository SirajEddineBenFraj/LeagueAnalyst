from dataclasses import replace

import pytest

from league_analyst.domain.builds import (
    Build,
    Choice,
    Damage,
    Threshold,
    adapt,
    plan_purchase,
    thresholds,
)
from league_analyst.domain.draft import Role, Side
from league_analyst.domain.items import Item
from league_analyst.domain.tiers import Tier, rank_champions, rank_duos, rank_items, recent
from tests.domain.test_pro_games import game

SWORD, ROD, CLOAK, WAND, STAFF, BOOTS, TREADS, ROBE = range(1, 9)
ITEMS = {
    SWORD: Item(SWORD, "Sword", 300, upgrades=True),
    ROD: Item(ROD, "Rod", 400, upgrades=True),
    CLOAK: Item(CLOAK, "Cloak", 450, upgrades=True),
    WAND: Item(WAND, "Wand", 1000, (ROD, ROD), upgrades=True),
    STAFF: Item(STAFF, "Staff", 3000, (WAND, CLOAK)),
    BOOTS: Item(BOOTS, "Boots", 300, tags=("Boots",), upgrades=True),
    TREADS: Item(TREADS, "Treads", 1100, (BOOTS, CLOAK), ("Boots", "SpellBlock")),
    ROBE: Item(ROBE, "Robe", 2800, (), ("SpellBlock",)),
}


@pytest.mark.parametrize(
    ("gold", "buys", "left"),
    [
        (100, (), 100),
        (450, (CLOAK,), 0),
        (850, (CLOAK, ROD), 0),
        (1000, (WAND,), 0),
        (1500, (WAND, CLOAK), 50),
        (3000, (STAFF,), 0),
        (3500, (STAFF, CLOAK), 50),
    ],
)
def test_spends_gold_on_the_best_parts(gold: int, buys: tuple[int, ...], left: int) -> None:
    plan = plan_purchase([STAFF, TREADS], [], gold, ITEMS)
    assert (sorted(plan.buys), plan.left) == (sorted(buys), left)
    assert plan.spent == gold - left


def test_parts_in_the_bag_are_not_bought_twice() -> None:
    plan = plan_purchase([STAFF], [WAND, CLOAK], 1550, ITEMS)
    assert (plan.buys, plan.left) == ((STAFF,), 0)
    one_rod = plan_purchase([STAFF], [ROD], 600, ITEMS)
    assert one_rod.buys == (WAND,)
    assert (one_rod.towards, one_rod.missing) == (STAFF, 2000)
    assert plan_purchase([STAFF], [STAFF], 500, ITEMS).buys == ()


def test_says_which_amounts_are_worth_waiting_for() -> None:
    assert thresholds(STAFF, [], ITEMS) == (
        Threshold(450, CLOAK),
        Threshold(1000, WAND),
        Threshold(3000, STAFF),
    )
    assert thresholds(STAFF, [WAND], ITEMS)[-1] == Threshold(2000, STAFF)


def build(against: str | None = None, **choices: tuple[Choice, ...]) -> Build:
    nothing: dict[str, tuple[Choice, ...]] = dict.fromkeys(
        ("starters", "boots", "cores", "popular", "spells"), ()
    )
    return Build(
        "Gnar", Role.TOP, against, "Test", 1000, 0.5,
        slots=(), runes=(), skills=(), priority=(), **{**nothing, **choices},
    )  # fmt: skip


def test_explains_what_changes_against_an_opponent() -> None:
    usual = build(popular=(Choice((STAFF,), 900, 450, 0.6), Choice((ROBE,), 200, 100, 0.2)))
    matchup = build("Rumble", popular=(Choice((ROBE,), 90, 50, 0.7), Choice((STAFF,), 80, 40, 0.6)))
    (change,) = adapt(usual, matchup, [("Rumble", Damage.MAGIC)], ITEMS)
    assert change.item == ROBE
    assert change.why == "Built in 70% of games against Rumble, and in 20% of games overall"
    rare = replace(matchup, popular=(Choice((ROBE,), 9, 5, 0.7),))
    assert adapt(usual, rare, [], ITEMS) == ()


def test_answers_a_team_with_one_kind_of_damage() -> None:
    usual = build(boots=(Choice((TREADS,), 9, 5, 0.5),), popular=(Choice((ROBE,), 9, 5, 0.5),))
    mages = [("Ahri", Damage.MAGIC), ("Lux", Damage.MAGIC), ("Rumble", Damage.MAGIC)]
    changes = adapt(usual, None, [*mages, ("Jax", Damage.PHYSICAL)], ITEMS)
    assert [change.item for change in changes] == [TREADS, ROBE]
    assert changes[0].why == "Ahri, Lux and Rumble deal mostly magic damage"
    assert adapt(usual, None, mages[:2], ITEMS) == ()


def test_tiers_follow_what_teams_fight_over() -> None:
    games = [game(n) for n in range(12)]
    games += [replace(game(n), bans={Side.BLUE: ("B-top",), Side.RED: ()}) for n in range(3)]
    champions = {entry.names[0]: entry for entry in rank_champions(games)}
    assert champions["B-top"].tier is Tier.S
    assert champions["B-top"].presence == 1
    assert champions["B-top"].won == 15


def test_a_few_lucky_wins_do_not_reach_the_top() -> None:
    lucky = [("Staff", Role.MID, True)] * 10
    proven = [("Robe", Role.MID, n % 3 > 0) for n in range(300)]
    unknown = [("Sword", Role.MID, True)] * 3
    ranked = rank_items([*lucky, *proven, *unknown])
    assert [(entry.names[0], entry.tier) for entry in ranked] == [
        ("Robe", Tier.S),
        ("Staff", Tier.A),
    ]


def test_duos_and_only_the_latest_games() -> None:
    old = replace(game(1), played_at=game(1).played_at.replace(year=2020))
    assert recent([old, game(1), game(2)]) == [game(1), game(2)]
    assert recent([]) == []
    duos = rank_duos([game(n) for n in range(12)])
    assert duos[0].names == ("B-bot", "B-support")
    assert (duos[0].games, duos[0].won) == (12, 12)
