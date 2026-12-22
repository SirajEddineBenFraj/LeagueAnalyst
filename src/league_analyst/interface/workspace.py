"""Where the application keeps its files, and which adapters it runs on."""

import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from importlib.util import find_spec
from pathlib import Path

from league_analyst.application.learn_fights import LearnFights
from league_analyst.application.report import GameReport
from league_analyst.application.review_pro import ReviewProGame
from league_analyst.application.review_replay import ReviewReplay
from league_analyst.application.review_vod import ReviewVod
from league_analyst.application.scout_jungler import ScoutJungler
from league_analyst.application.study_matchup import StudyMatchup
from league_analyst.application.train import Knowledge, TrainModels
from league_analyst.domain.engagement import FightJudge, FightKnowledge
from league_analyst.domain.items import Item
from league_analyst.domain.prep import Play, Prep, Squad
from league_analyst.domain.pro_games import ProGame
from league_analyst.domain.series import Series
from league_analyst.domain.stats import Armory
from league_analyst.domain.tier_list import TierList
from league_analyst.infrastructure.broadcast_reader import BroadcastReader
from league_analyst.infrastructure.champions import ChampionCatalog
from league_analyst.infrastructure.item_catalog import load_items
from league_analyst.infrastructure.json_store import JsonStore
from league_analyst.infrastructure.lane_source import RecordedLanes
from league_analyst.infrastructure.layout import BroadcastLayout
from league_analyst.infrastructure.leaguepedia import Leaguepedia
from league_analyst.infrastructure.minimap_detector import ChampionLocator, NoLocator, YoloLocator
from league_analyst.infrastructure.opgg import OpGg
from league_analyst.infrastructure.oracles_elixir import OraclesElixirHistory
from league_analyst.infrastructure.pro_builds import ProBuilds
from league_analyst.infrastructure.pro_fights import ProFights
from league_analyst.infrastructure.pro_library import ProLibrary
from league_analyst.infrastructure.pro_reader import LeaguepediaReader
from league_analyst.infrastructure.ranked_builds import RankedBuilds
from league_analyst.infrastructure.ranked_games import ChallengerGames
from league_analyst.infrastructure.ranked_players import RankedPlayers
from league_analyst.infrastructure.replay_reader import RoflReader
from league_analyst.infrastructure.riot_api import RiotMatches, load_key
from league_analyst.infrastructure.saved_files import SavedFiles
from league_analyst.infrastructure.sklearn_fitter import SklearnFitter
from league_analyst.infrastructure.youtube import YouTube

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

    def match_history(self) -> OraclesElixirHistory:
        return OraclesElixirHistory(sorted(self.match_data.glob("*.csv")))

    def train_models(self) -> TrainModels:
        history = self.match_history()
        return TrainModels(history, history, SklearnFitter())

    @property
    def fights_file(self) -> Path:
        return self.root / "data" / "models" / "fight-model.json"

    @property
    def fights(self) -> JsonStore[FightKnowledge]:
        return JsonStore(FightKnowledge, self.fights_file)

    def armory(self) -> Armory:
        items = load_items(self.champions / "item.json", for_sale=False)
        return Armory(self.catalog().stats(), items)

    def load_fights(self) -> FightJudge | None:
        """None until `league-analyst learn-fights` has run."""
        try:
            return FightJudge(self.fights.load(), self.armory())
        except FileNotFoundError:
            return None

    def pro_fights(self) -> ProFights:
        return ProFights(self.wiki(), self.pro_library().games(), self.armory())

    def learn_fights(self) -> LearnFights:
        return LearnFights(self.pro_fights(), SklearnFitter())

    def pro_library(self) -> ProLibrary:
        return ProLibrary(self.root / "data" / "pro-games.sqlite")

    def wiki(self) -> Leaguepedia:
        return Leaguepedia(self.root / "data" / "pro")

    def review_pro(self, knowledge: Knowledge) -> ReviewProGame:
        reader = LeaguepediaReader(self.wiki(), self.catalog())
        return ReviewProGame(reader, knowledge, self.load_fights())

    @property
    def uploads(self) -> Path:
        return self.root / "data" / "uploads"

    def report_file(self, name: str) -> Path:
        return self.root / "reports" / f"{name}.json"

    def report(self, name: str) -> JsonStore[GameReport]:
        return JsonStore(GameReport, self.report_file(name))

    def report_names(self) -> list[str]:
        """Newest first."""
        files = (self.root / "reports").glob("*.json")
        return [file.stem for file in sorted(files, key=lambda f: f.stat().st_mtime, reverse=True)]

    def review_vod(self, layout: str, knowledge: Knowledge) -> ReviewVod:
        screen = JsonStore(BroadcastLayout, self.root / "layouts" / f"{layout}.json").load()
        catalog = self.catalog()
        reader = BroadcastReader(screen, catalog, self._locator(catalog))
        return ReviewVod(reader, knowledge)

    def review_replay(self, knowledge: Knowledge) -> ReviewReplay:
        reader = RoflReader(self.riot(), self.catalog())
        return ReviewReplay(reader, knowledge, self.load_fights())

    def riot(self) -> RiotMatches:
        return RiotMatches(load_key(self.riot_key), self.root / "data" / "matches")

    def youtube(self) -> YouTube:
        key = load_key(self.root / "data" / "youtube-key.txt", "YOUTUBE_API_KEY")
        return YouTube(key, self.root / "data" / "videos")

    def plans(self) -> SavedFiles[Series]:
        return SavedFiles(Series, self.root / "data" / "plans")

    def preps(self) -> SavedFiles[Prep]:
        return SavedFiles(Prep, self.root / "data" / "preps")

    def squads(self) -> SavedFiles[Squad]:
        return SavedFiles(Squad, self.root / "data" / "squads")

    def plays(self) -> SavedFiles[Play]:
        return SavedFiles(Play, self.root / "data" / "plays")

    def tier_lists(self) -> SavedFiles[TierList]:
        return SavedFiles(TierList, self.root / "data" / "tier-lists")

    def opgg(self) -> OpGg:
        return OpGg(self.root / "data" / "opgg")

    def ranked_builds(self) -> RankedBuilds:
        return RankedBuilds(self.opgg())

    def ranked_players(self) -> RankedPlayers:
        return RankedPlayers(self.opgg())

    def pro_builds(self) -> ProBuilds:
        return ProBuilds(self.wiki(), self.root / "data" / "pro", self.items())

    def items(self) -> Mapping[int, Item]:
        return load_items(self.champions / "item.json")

    def lanes(self) -> RecordedLanes:
        return RecordedLanes(self.wiki(), self.riot(), self.catalog(), self.items())

    def scout_jungler(self, library: Sequence[ProGame]) -> ScoutJungler:
        return ScoutJungler(library, self.lanes())

    def study_matchup(self, library: Sequence[ProGame]) -> StudyMatchup:
        ranked = ChallengerGames(self.opgg(), self.riot(), self.catalog())
        return StudyMatchup(library, self.lanes(), ranked)

    @property
    def riot_key(self) -> Path:
        return self.root / "data" / "riot-key.txt"

    def has_riot_key(self) -> bool:
        return load_key(self.riot_key) is not None

    def has_champions(self) -> bool:
        return (self.champions / "champion.json").is_file()

    def is_ready(self) -> bool:
        """False until the first update has run."""
        return self.has_champions() and self.knowledge_file.is_file()

    def catalog(self) -> ChampionCatalog:
        if not self.has_champions():
            raise FileNotFoundError("Get the newest games first, on the Data page")
        return ChampionCatalog.load(self.champions)

    def load_knowledge(self) -> Knowledge:
        try:
            return self.knowledge.load()
        except FileNotFoundError as error:
            raise FileNotFoundError("Get the newest games first, on the Data page") from error

    def _locator(self, catalog: ChampionCatalog) -> ChampionLocator:
        if self.minimap_detector.is_file() and find_spec("ultralytics"):
            return YoloLocator(self.minimap_detector, catalog)
        logger.warning("The minimap detector is not installed, so fights won't show numbers")
        return NoLocator()
