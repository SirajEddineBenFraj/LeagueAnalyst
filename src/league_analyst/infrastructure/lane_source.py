"""Opens the lanes of a game, from the wiki or from Riot."""

import logging
from collections.abc import Mapping

from league_analyst.domain.items import Item
from league_analyst.domain.pro_games import ProGame
from league_analyst.domain.vod import Pause, Vod
from league_analyst.infrastructure.champions import ChampionCatalog
from league_analyst.infrastructure.leaguepedia import Leaguepedia, LeaguepediaError, vod_from
from league_analyst.infrastructure.riot_api import RiotMatches
from league_analyst.infrastructure.riot_lanes import LaneReader

logger = logging.getLogger(__name__)


class RecordedLanes:
    def __init__(
        self,
        wiki: Leaguepedia,
        riot: RiotMatches,
        catalog: ChampionCatalog,
        items: Mapping[int, Item],
    ) -> None:
        self._wiki = wiki
        self._riot = riot
        self._catalog = catalog
        self._items = items

    def open(self, game: ProGame) -> LaneReader | None:
        source = self._wiki.match if game.has_timeline else self._riot.fetch
        found = source(game.game_id)
        return LaneReader(game, *found, self._catalog.display_name, self._items) if found else None

    def videos(self, pauses: Mapping[str, tuple[Pause, ...]]) -> Mapping[str, Vod]:
        try:
            links = self._wiki.videos(*pauses)
        except LeaguepediaError:
            logger.warning("Leaguepedia is busy, so these games have no video for now")
            return {}
        return {
            game_id: vod
            for game_id, link in links.items()
            if (vod := vod_from(link, pauses[game_id]))
        }
