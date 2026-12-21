"""Item names, costs and recipes from Riot's Data Dragon."""

import json
from collections.abc import Mapping
from pathlib import Path

from league_analyst.domain.items import Item

SUMMONERS_RIFT = "11"


def load_items(file: Path) -> Mapping[int, Item]:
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
        )
        for number, entry in listing.items()
        if entry["gold"]["purchasable"] and entry["maps"].get(SUMMONERS_RIFT)
    }
