"""Champion names and icons from Riot's Data Dragon."""

import json
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from league_analyst.domain.builds import Damage
from league_analyst.domain.stats import BaseStats
from league_analyst.infrastructure.layout import Frame


@dataclass(frozen=True)
class ChampionCatalog:
    """Riot's files say "MonkeyKing" where players and match data say "Wukong"."""

    names: dict[str, str]
    folder: Path
    numbers: dict[int, str] = field(default_factory=dict)
    patch: str | None = None

    @classmethod
    def load(cls, folder: Path) -> "ChampionCatalog":
        listing = json.loads((folder / "champion.json").read_text(encoding="utf-8"))
        champions = listing["data"]
        return cls(
            names={key: entry["name"] for key, entry in champions.items()},
            folder=folder,
            numbers={int(c["key"]): c["name"] for c in champions.values() if "key" in c},
            patch=listing.get("version"),
        )

    def damage(self) -> dict[str, Damage]:
        """What each champion mostly deals, by Riot's own ratings. Leaves out even ones."""
        listing = json.loads((self.folder / "champion.json").read_text(encoding="utf-8"))["data"]
        ratings = {entry["name"]: entry.get("info", {}) for entry in listing.values()}
        return {
            name: Damage.MAGIC if info["magic"] > info["attack"] else Damage.PHYSICAL
            for name, info in ratings.items()
            if info.get("magic", 0) != info.get("attack", 0)
        }

    def stats(self) -> dict[str, BaseStats]:
        """Under both names of each champion, because match data uses the other one."""
        listing = json.loads((self.folder / "champion.json").read_text(encoding="utf-8"))["data"]
        found = {}
        for key, entry in listing.items():
            if stats := entry.get("stats"):
                found[key] = found[entry["name"]] = BaseStats(
                    health=(stats["hp"], stats["hpperlevel"]),
                    armor=(stats["armor"], stats["armorperlevel"]),
                    magic_resist=(stats["spellblock"], stats["spellblockperlevel"]),
                    attack=(stats["attackdamage"], stats["attackdamageperlevel"]),
                )
        return found

    def icon(self, key: str) -> Frame:
        # OpenCV cannot open paths with accents on Windows, so Python reads the file.
        data = np.fromfile(self.folder / f"{key}.png", dtype=np.uint8)
        image = cv2.imdecode(data, cv2.IMREAD_COLOR)
        if image is None:
            raise ValueError(f"{key}.png is not a readable image")
        return np.asarray(image, dtype=np.uint8)

    def display_name(self, key: str) -> str | None:
        """Accepts any capitalisation, because other tools write "FiddleSticks"."""
        folded = {known.casefold(): name for known, name in self.names.items()}
        return folded.get(key.casefold())

    def name_of_number(self, number: int) -> str | None:
        """Riot's match service lists bans by number, with -1 for no ban."""
        return self.numbers.get(number)
