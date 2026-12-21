"""Watches a broadcast and writes down what it shows."""

import logging
from pathlib import Path

from league_analyst.application.ports import Picks, VodScan
from league_analyst.domain.hud import HudReading
from league_analyst.domain.minimap import Sighting
from league_analyst.infrastructure.champions import ChampionCatalog
from league_analyst.infrastructure.hud_reader import HudReader
from league_analyst.infrastructure.layout import BroadcastLayout
from league_analyst.infrastructure.minimap_detector import ChampionLocator
from league_analyst.infrastructure.portraits import PortraitReader
from league_analyst.infrastructure.video import Video

logger = logging.getLogger(__name__)

STEP_SECONDS = 2.0
# Early in the game, before champions that transform change their portrait.
PORTRAIT_FRAMES = 60
PROGRESS_EVERY_FRAMES = 150


class BroadcastReader:
    def __init__(
        self, layout: BroadcastLayout, catalog: ChampionCatalog, locator: ChampionLocator
    ) -> None:
        self._layout = layout
        self._catalog = catalog
        self._locator = locator
        self._hud = HudReader(layout)

    def read(self, video: Path, start: float, end: float | None, picks: Picks | None) -> VodScan:
        source = Video(video)
        end = min(end or source.duration, source.duration)
        portraits = PortraitReader(self._layout, self._catalog)
        readings: list[HudReading] = []
        sightings: list[Sighting] = []
        in_game = 0
        for number, (second, frame) in enumerate(source.frames(start, end, STEP_SECONDS)):
            if number % PROGRESS_EVERY_FRAMES == 0:
                logger.info("Watched %d of %d minutes", (second - start) // 60, (end - start) // 60)
            reading = self._hud.read(second, frame)
            readings.append(reading)
            if reading.clock is None:
                continue
            in_game += 1
            for champion, x, y in self._locator.locate(self._layout.minimap.cut(frame)):
                sightings.append(Sighting(second, champion, x, y))
            if picks is None:
                portraits.look(frame)
                if in_game == PORTRAIT_FRAMES:
                    picks = portraits.draft()
        return VodScan(tuple(readings), tuple(sightings), picks or portraits.draft())
