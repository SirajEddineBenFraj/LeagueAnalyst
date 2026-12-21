"""Champion names and icons from Riot's Data Dragon."""

import json
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from league_analyst.infrastructure.layout import Frame


@dataclass(frozen=True)
class ChampionCatalog:
    """Riot's files say "MonkeyKing" where players and match data say "Wukong"."""

    names: dict[str, str]
    folder: Path

    @classmethod
    def load(cls, folder: Path) -> "ChampionCatalog":
        listing = json.loads((folder / "champion.json").read_text(encoding="utf-8"))
        return cls({key: entry["name"] for key, entry in listing["data"].items()}, folder)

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
