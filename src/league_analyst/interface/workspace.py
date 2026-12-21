"""Where the application keeps its files, and which adapters it runs on."""

import logging
from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path

from league_analyst.application.review_vod import GameReport, ReviewVod
from league_analyst.application.train import Knowledge, TrainModels
from league_analyst.infrastructure.broadcast_reader import BroadcastReader
from league_analyst.infrastructure.champions import ChampionCatalog
from league_analyst.infrastructure.json_store import JsonStore
from league_analyst.infrastructure.layout import BroadcastLayout
from league_analyst.infrastructure.minimap_detector import ChampionLocator, NoLocator, YoloLocator
from league_analyst.infrastructure.oracles_elixir import OraclesElixirHistory
from league_analyst.infrastructure.sklearn_fitter import SklearnFitter

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Workspace:
    root: Path = Path()

    @property
    def match_data(self) -> Path:
        return self.root / "data" / "raw"

    @property
    def champions(self) -> Path:
        return self.root / "data" / "champions"

    @property
    def minimap_detector(self) -> Path:
        return self.root / "data" / "models" / "yolo11s-minimap.pt"

    @property
    def knowledge_file(self) -> Path:
        return self.root / "data" / "models" / "knowledge.json"

    @property
    def knowledge(self) -> JsonStore[Knowledge]:
        return JsonStore(Knowledge, self.knowledge_file)

    def train_models(self) -> TrainModels:
        return TrainModels(
            OraclesElixirHistory(sorted(self.match_data.glob("*.csv"))), SklearnFitter()
        )

    def report(self, name: str) -> JsonStore[GameReport]:
        return JsonStore(GameReport, self.root / "reports" / f"{name}.json")

    def report_names(self) -> list[str]:
        """Newest first."""
        files = (self.root / "reports").glob("*.json")
        return [file.stem for file in sorted(files, key=lambda f: f.stat().st_mtime, reverse=True)]

    def review_vod(self, layout: str) -> ReviewVod:
        if not (self.champions / "champion.json").is_file():
            raise FileNotFoundError("Run `league-analyst fetch-vision` first")
        screen = JsonStore(BroadcastLayout, self.root / "layouts" / f"{layout}.json").load()
        catalog = ChampionCatalog.load(self.champions)
        reader = BroadcastReader(screen, catalog, self._locator(catalog))
        return ReviewVod(reader, self.load_knowledge())

    def load_knowledge(self) -> Knowledge:
        try:
            return self.knowledge.load()
        except FileNotFoundError as error:
            raise FileNotFoundError("Run `league-analyst train` first") from error

    def _locator(self, catalog: ChampionCatalog) -> ChampionLocator:
        if self.minimap_detector.is_file() and find_spec("ultralytics"):
            return YoloLocator(self.minimap_detector, catalog)
        logger.warning("The minimap detector is not installed, so fights won't show numbers")
        return NoLocator()
