"""Finds champion icons on the minimap with a YOLO model."""

import os
from pathlib import Path
from typing import Protocol

from league_analyst.infrastructure.champions import ChampionCatalog
from league_analyst.infrastructure.layout import Frame

IMAGE_SIZE = 256
LOWEST_CONFIDENCE = 0.5

type Spot = tuple[str, float, float]
"""Champion, x and y, from 0 to 1."""


class ChampionLocator(Protocol):
    def locate(self, minimap: Frame) -> list[Spot]: ...


class NoLocator:
    """Used when the optional detector is not installed. Everything else still works."""

    def locate(self, minimap: Frame) -> list[Spot]:
        return []


class YoloLocator:
    def __init__(self, weights: Path, catalog: ChampionCatalog) -> None:
        # Keeps the library from sending usage statistics. It has to be set before the import.
        os.environ.setdefault("YOLO_OFFLINE", "true")
        from ultralytics import YOLO

        self._model = YOLO(weights)
        self._names = {i: catalog.display_name(key) for i, key in self._model.names.items()}

    def locate(self, minimap: Frame) -> list[Spot]:
        (found,) = self._model.predict(
            minimap, imgsz=IMAGE_SIZE, conf=LOWEST_CONFIDENCE, verbose=False
        )
        spots = []
        for box in found.boxes:
            name = self._names[int(box.cls)]
            x, y, *_ = box.xywhn[0].tolist()
            if name:
                spots.append((name, float(x), float(y)))
        return spots
