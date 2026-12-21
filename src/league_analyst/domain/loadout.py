"""What a champion usually has at some point of a professional game."""

from bisect import bisect_right
from collections.abc import Sequence

from league_analyst.domain.builds import Build, Items, plan_purchase
from league_analyst.domain.draft import Role

MINUTES = (5, 10, 15, 20, 25, 30, 35)
# Averages of 939 professional games: the gold everyone's items cost, and their levels.
ITEM_VALUE = {
    Role.TOP: (1236, 2834, 4644, 6553, 8250, 9926, 11307),
    Role.JUNGLE: (1402, 3075, 4581, 6699, 8499, 10220, 11791),
    Role.MID: (1299, 2893, 3883, 5461, 7078, 8669, 10180),
    Role.BOT: (1252, 3035, 5120, 7385, 9592, 11934, 14265),
    Role.SUPPORT: (475, 1525, 2779, 3997, 5052, 6070, 7059),
}
LEVELS = {
    Role.TOP: (5.2, 8.4, 11.3, 13.6, 15.4, 17.0, 18.0),
    Role.JUNGLE: (4.6, 7.5, 9.9, 12.0, 13.7, 15.3, 16.6),
    Role.MID: (5.3, 8.5, 10.7, 12.8, 14.6, 16.0, 17.2),
    Role.BOT: (4.1, 7.0, 9.3, 11.5, 13.3, 14.8, 16.4),
    Role.SUPPORT: (3.7, 5.8, 7.4, 8.9, 10.5, 12.1, 13.4),
}


def usual_level(role: Role, minute: float) -> int:
    return max(1, round(_between(LEVELS[role], minute)))


def usual_items(build: Build, minute: float, items: Items) -> tuple[int, ...]:
    """Follows the most common build with the gold this role usually has spent by now."""
    gold = round(_between(ITEM_VALUE[build.role], minute))
    return plan_purchase(path_of(build), [], gold, items).buys


def path_of(build: Build) -> tuple[int, ...]:
    """The first core item, boots, the rest of the core, and then what usually follows."""
    core = build.cores[0].ids if build.cores else ()
    boots = build.boots[0].ids if build.boots else ()
    later = [choice.ids[0] for slot in build.slots for choice in slot if choice.ids]
    return tuple(dict.fromkeys((*core[:1], *boots, *core[1:], *later)))


def _between(values: Sequence[float], minute: float) -> float:
    """In a straight line between the known minutes, and flat outside them."""
    if minute <= MINUTES[0]:
        return values[0] * max(0.0, minute) / MINUTES[0]
    index = bisect_right(MINUTES, minute) - 1
    if index == len(MINUTES) - 1:
        return values[-1]
    share = (minute - MINUTES[index]) / (MINUTES[index + 1] - MINUTES[index])
    return values[index] + (values[index + 1] - values[index]) * share
