import json
from pathlib import Path

from league_analyst.infrastructure.item_catalog import load_items


def entry(name: str, *, rift: bool = True, sold: bool = True) -> dict[str, object]:
    return {"name": name, "gold": {"total": 100, "purchasable": sold}, "maps": {"11": rift}}


def test_only_what_the_shop_on_the_rift_sells(tmp_path: Path) -> None:
    file = tmp_path / "item.json"
    listing = {
        "3078": entry("Trinity Force"),
        "323078": entry("Trinity Force"),
        "663172": entry("Zephyr"),
        "3040": entry("Seraph's Embrace", sold=False),
        "3599": entry("Kalista's Spear", rift=False),
    }
    file.write_text(json.dumps({"data": listing}), encoding="utf-8")
    assert set(load_items(file)) == {3078}
    assert len(load_items(file, for_sale=False)) == len(listing)
