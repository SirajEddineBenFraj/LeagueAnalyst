import pytest

from league_analyst.domain.builds import Build, Choice
from league_analyst.domain.draft import Role
from league_analyst.domain.item_gains import item_gains
from league_analyst.domain.items import Item
from league_analyst.domain.loadout import path_of, usual_items, usual_level
from league_analyst.domain.stats import Armory, BaseStats

SWORD, BLADE, SHOES, ROBE = 1, 2, 3, 4
ITEMS = {
    SWORD: Item(SWORD, "Sword", 400, upgrades=True, attack=10),
    BLADE: Item(BLADE, "Blade", 3000, (SWORD,), attack=60, health=300),
    SHOES: Item(SHOES, "Shoes", 1100, tags=("Boots",)),
    ROBE: Item(ROBE, "Robe", 2800, magic_resist=50),
}


def test_a_body_grows_with_levels_and_items() -> None:
    armory = Armory({"Gnar": BaseStats((540, 79), (32, 4), (30, 1), (60, 3))}, ITEMS)
    start = armory.body("Gnar", 1, [])
    late = armory.body("Gnar", 18, [BLADE, ROBE, 999])
    assert start is not None
    assert late is not None
    assert (start.health, start.armor) == (540, 32)
    # At level 18 Riot's formula gives exactly 17 levels' worth.
    assert late.health == pytest.approx(540 + 17 * 79 + 300)
    assert (late.magic_resist, late.attack) == (pytest.approx(97), pytest.approx(171))
    assert armory.body("Unknown", 5, []) is None
    assert armory.value([BLADE, SHOES, 999]) == 4100


def build() -> Build:
    def one(*ids: int) -> tuple[Choice, ...]:
        return (Choice(ids, 100, 50, 0.5),)

    return Build(
        "Gnar", Role.TOP, None, "Test", 100, 0.5,
        starters=(), boots=one(SHOES), cores=one(BLADE, ROBE), slots=(one(ROBE),), popular=(),
        spells=(), runes=(), skills=(), priority=(),
    )  # fmt: skip


def test_usual_items_follow_the_build_with_typical_gold() -> None:
    assert path_of(build()) == (BLADE, SHOES, ROBE)
    assert usual_items(build(), 5, ITEMS) == (SWORD,)
    assert usual_items(build(), 15, ITEMS) == (BLADE, SHOES)
    assert usual_items(build(), 35, ITEMS) == (BLADE, SHOES, ROBE)
    assert usual_level(Role.TOP, 0) == 1
    assert usual_level(Role.TOP, 12.5) == 10
    assert usual_level(Role.SUPPORT, 60) == 13


def test_an_item_only_competes_with_others_at_the_same_point() -> None:
    first = [Choice((BLADE,), 5000, 2600, 0), Choice((ROBE,), 5000, 2400, 0)]
    again = [Choice((BLADE,), 5000, 2600, 0), Choice((SWORD,), 10, 10, 0)]
    # Games that reach a fourth item are won more often, whatever the item is.
    late = [Choice((BLADE,), 1000, 700, 0), Choice((ROBE,), 1000, 700, 0)]
    gains = item_gains("Gnar", ["Jax"], {1: [*first, *again], 4: late, 9: late}, {})
    opening, fourth = gains.singles
    assert (opening.number, opening.games) == (1, 15010)
    blade, robe = opening.items
    assert (blade.path, blade.games) == ((BLADE,), 10000)
    assert blade.is_clear
    assert robe.gain < 0
    assert [item.gain for item in fourth.items] == [0, 0]
    assert not fourth.items[0].is_clear


def test_rare_items_are_left_out() -> None:
    many = [Choice((BLADE,), 100_000, 50_000, 0), Choice((ROBE,), 200, 190, 0)]
    (step,) = item_gains("Gnar", ["Jax"], {1: many}, {}).singles
    assert [item.path for item in step.items] == [(BLADE,)]
