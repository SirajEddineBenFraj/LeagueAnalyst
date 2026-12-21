"""Item names, costs and recipes from Riot's Data Dragon."""

import json
from collections.abc import Mapping
from pathlib import Path

from league_analyst.domain.items import Item

SUMMONERS_RIFT = "11"


STATS = {
    "health": "FlatHPPoolMod",
    "armor": "FlatArmorMod",
    "magic_resist": "FlatSpellBlockMod",
    "attack": "FlatPhysicalDamageMod",
    "magic": "FlatMagicDamageMod",
}


def load_items(file: Path, *, for_sale: bool = True) -> Mapping[int, Item]:
    """Without `for_sale`, this includes items that only upgrades and quests give."""
    if not file.is_file():
        raise FileNotFoundError("Run `league-analyst fetch-vision` first")
    listing = json.loads(file.read_text(encoding="utf-8"))["data"]
    return {
        int(number): Item(
            int(number),
            entry["name"],
            entry["gold"]["total"],
            parts=tuple(int(part) for part in entry.get("from", ())),
            tags=tuple(entry.get("tags", ())),
            upgrades=bool(entry.get("into")),
            **{ours: entry.get("stats", {}).get(theirs, 0) for ours, theirs in STATS.items()},
        )
        for number, entry in listing.items()
        if not for_sale or (entry["gold"]["purchasable"] and entry["maps"].get(SUMMONERS_RIFT))
    }
