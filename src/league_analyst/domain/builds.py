"""Item builds: what works, what changes against a matchup, and what to buy with some gold."""

from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from itertools import product

from league_analyst.domain.draft import Role
from league_analyst.domain.events import join
from league_analyst.domain.items import Item

FEWEST_GAMES = 50
CLEARLY_MORE = 1.4
MOST_ENEMIES = 3

type Items = Mapping[int, Item]


class Damage(StrEnum):
    PHYSICAL = "physical"
    MAGIC = "magic"


@dataclass(frozen=True)
class Choice:
    """Things bought together, and how it went."""

    ids: tuple[int, ...]
    games: int
    won: int
    share: float
    """The share of players who chose this."""


@dataclass(frozen=True)
class RunePage:
    primary: int
    runes: tuple[int, ...]
    secondary: int
    secondary_runes: tuple[int, ...]
    shards: tuple[int, ...]
    games: int
    won: int


@dataclass(frozen=True)
class Opponent:
    champion: str
    games: int
    win_rate: float
    """Mine against them."""


@dataclass(frozen=True)
class Build:
    champion: str
    role: Role
    against: str | None
    source: str
    games: int
    win_rate: float
    starters: tuple[Choice, ...]
    boots: tuple[Choice, ...]
    cores: tuple[Choice, ...]
    """Whole paths of three items."""
    slots: tuple[tuple[Choice, ...], ...]
    """Single items, for the slots after the core."""
    popular: tuple[Choice, ...]
    """Single items, whenever they were bought."""
    spells: tuple[Choice, ...]
    runes: tuple[RunePage, ...]
    skills: tuple[str, ...]
    """Which ability gets a point at each level."""
    priority: tuple[str, ...]
    good_against: tuple[Opponent, ...] = ()
    bad_against: tuple[Opponent, ...] = ()
    lane_winner: str | None = None
    solo_kill_winner: str | None = None
    style: str | None = None
    tip: str | None = None


@dataclass(frozen=True)
class Change:
    """One thing to build differently, and why."""

    item: int
    why: str


@dataclass(frozen=True)
class Purchase:
    buys: tuple[int, ...]
    spent: int
    left: int
    towards: int | None
    """The item these parts build into."""
    missing: int
    """Gold until that item is finished."""


@dataclass(frozen=True)
class Threshold:
    gold: int
    item: int


def adapt(
    usual: Build, matchup: Build | None, enemies: Sequence[tuple[str, Damage | None]], items: Items
) -> tuple[Change, ...]:
    """Compares this game with a normal one."""
    changes = []
    if matchup:
        before = {choice.ids[0]: choice.share for choice in usual.popular if choice.ids}
        for choice in matchup.popular:
            share = before.get(choice.ids[0], 0)
            if choice.games >= FEWEST_GAMES and choice.share >= max(0.2, share * CLEARLY_MORE):
                normally = f"{share:.0%} of" if share else "very few"
                why = (
                    f"Built in {choice.share:.0%} of games against {matchup.against}, and in "
                    f"{normally} games overall"
                )
                changes.append(Change(choice.ids[0], why))
    for damage, stat, name in (
        (Damage.PHYSICAL, "Armor", "physical"),
        (Damage.MAGIC, "SpellBlock", "magic"),
    ):
        dealers = [champion for champion, kind in enemies if kind is damage]
        if len(dealers) < MOST_ENEMIES:
            continue
        why = f"{join(dealers)} deal mostly {name} damage"
        options = [
            *(matchup.boots if matchup else ()),
            *usual.boots,
            *usual.popular,
            *(choice for slot in usual.slots for choice in slot),
        ]
        fitting = [
            choice.ids[0]
            for choice in options
            if choice.ids and stat in items.get(choice.ids[0], Item(0, "", 0)).tags
        ]
        boots = [i for i in fitting if items[i].is_boots]
        others = [i for i in fitting if not items[i].is_boots]
        known = {change.item for change in changes}
        changes += [Change(i, why) for i in (*boots[:1], *others[:1]) if i not in known]
    return tuple(changes)


def missing_gold(target: int, owned: Counter[int], items: Items) -> int:
    """What is left to pay for an item. Uses up the parts it finds in `owned`."""
    if owned[target] > 0:
        owned[target] -= 1
        return 0
    item = items[target]
    parts = [part for part in item.parts if part in items]
    recipe = item.cost - sum(items[part].cost for part in parts)
    return recipe + sum(missing_gold(part, owned, items) for part in parts)


def plan_purchase(
    targets: Sequence[int], owned: Sequence[int], gold: int, items: Items
) -> Purchase:
    """The most useful thing to do with this gold, following the build in order."""
    bag, left = Counter(owned), gold
    buys: list[int] = []
    for target in targets:
        if target not in items:
            continue
        after = bag.copy()
        cost = missing_gold(target, after, items)
        if cost == 0:
            bag = after
            continue
        if cost <= left:
            buys.append(target)
            left -= cost
            bag = after
            continue
        spent, parts = _most_progress(target, bag.copy(), left, items)
        buys += parts
        return Purchase(tuple(buys), gold - left + spent, left - spent, target, cost - spent)
    return Purchase(tuple(buys), gold - left, left, None, 0)


def thresholds(target: int, owned: Sequence[int], items: Items) -> tuple[Threshold, ...]:
    """The amounts of gold worth waiting for: each large part, and then the item itself."""
    bag = Counter(owned)
    found = {}
    for part in dict.fromkeys(items[target].parts):
        if part in items and (cost := missing_gold(part, bag.copy(), items)):
            found[cost] = Threshold(cost, part)
    if cost := missing_gold(target, bag.copy(), items):
        found[cost] = Threshold(cost, target)
    return tuple(found[cost] for cost in sorted(found))


def _most_progress(
    target: int, owned: Counter[int], gold: int, items: Items
) -> tuple[int, list[int]]:
    """Whole parts first, because they give more than loose pieces for the same gold."""
    parts = set(items[target].parts)

    def value(option: tuple[int, list[int]]) -> tuple[int, int, int]:
        spent, bought = option
        whole = sum(items[item].cost for item in bought if item in parts)
        return whole, spent, -len(bought)

    affordable = [option for option in _options(target, owned, items) if option[0] <= gold]
    return max(affordable, key=value)


def _options(target: int, owned: Counter[int], items: Items) -> list[tuple[int, list[int]]]:
    """Every way to pay for some of an item: nothing, parts of it, or all of it."""
    if owned[target] > 0:
        owned[target] -= 1
        return [(0, [])]
    whole = missing_gold(target, owned.copy(), items)
    parts = [_options(part, owned, items) for part in items[target].parts if part in items]
    # Recipes have at most three parts with two levels under them, so this stays small.
    mixes = {(0, ()): [], (whole, (target,)): [target]}
    for mix in product(*parts):
        chosen = [item for _, bought in mix for item in bought]
        mixes[sum(cost for cost, _ in mix), tuple(sorted(chosen))] = chosen
    return [(cost, chosen) for (cost, _), chosen in mixes.items()]
