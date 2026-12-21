"""Where the application keeps its files, and which adapters it runs on."""

from dataclasses import dataclass
from pathlib import Path

from league_analyst.application.train import DraftKnowledge, TrainDraftModel
from league_analyst.infrastructure.json_store import JsonStore
from league_analyst.infrastructure.oracles_elixir import OraclesElixirHistory
from league_analyst.infrastructure.sklearn_fitter import SklearnFitter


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
    def draft_knowledge(self) -> JsonStore[DraftKnowledge]:
        return JsonStore(DraftKnowledge, self.root / "data" / "models" / "draft.json")

    def train_draft_model(self) -> TrainDraftModel:
        return TrainDraftModel(
            OraclesElixirHistory(sorted(self.match_data.glob("*.csv"))), SklearnFitter()
        )
