"""Items, and what they are made of."""

from dataclasses import dataclass

CHEAPEST_FINISHED_ITEM = 2000


@dataclass(frozen=True)
class Item:
    number: int
    name: str
    cost: int
    """Everything it costs, parts included."""
    parts: tuple[int, ...] = ()
    tags: tuple[str, ...] = ()
    upgrades: bool = False
    """True if it can still be built into something."""
    health: float = 0
    armor: float = 0
    magic_resist: float = 0
    attack: float = 0
    magic: float = 0

    @property
    def is_finished(self) -> bool:
        return self.cost >= CHEAPEST_FINISHED_ITEM and not self.upgrades and not self.is_boots

    @property
    def is_boots(self) -> bool:
        return "Boots" in self.tags
