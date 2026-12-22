"""The part of the app that judges fights people set up themselves."""

from concurrent.futures import ThreadPoolExecutor
from typing import Any

from pydantic import TypeAdapter
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.routing import Route

from league_analyst.domain.draft import Role, Side
from league_analyst.domain.engagement import (
    Engagement,
    Fighter,
    FightJudge,
    Standoff,
    assess,
    equip,
)
from league_analyst.domain.loadout import usual_items, usual_level
from league_analyst.infrastructure.opgg import OpGgError
from league_analyst.interface.answers import answer
from league_analyst.interface.workspace import Workspace

MOST_FIGHTERS = 10
MOST_ITEMS = 7
QUESTIONS_AT_ONCE = 3

type Json = dict[str, Any]


class FightsApi:
    def __init__(self, workspace: Workspace) -> None:
        self._workspace = workspace
        self._judge: tuple[float, FightJudge] | None = None

    @property
    def routes(self) -> list[Route]:
        return [
            Route("/api/fight", answer(self.fight), methods=["POST"]),
            Route("/api/fight/loadouts", answer(self.loadouts), methods=["POST"]),
        ]

    async def fight(self, request: Request) -> Json:
        body = await request.json()
        judge = await run_in_threadpool(self._load)
        fighters = TypeAdapter(list[Fighter]).validate_python(body["fighters"])
        if len(fighters) > MOST_FIGHTERS or any(len(f.items) > MOST_ITEMS for f in fighters):
            raise ValueError("A fight has up to ten champions, with up to seven items each")
        ready = tuple(equip(fighter, judge.armory) for fighter in fighters)
        standoff = Standoff(int(body["clock"]), ready)
        found = assess(Side(body["side"]), standoff, judge.knowledge.model)
        return {
            "engagement": TypeAdapter(Engagement | None).dump_python(found, mode="json"),
            "itemLead": standoff.item_lead,
            "levelLead": standoff.level_lead,
            "accuracy": judge.knowledge.quality.accuracy,
            "fights": judge.knowledge.quality.games,
        }

    async def loadouts(self, request: Request) -> Json:
        """The items and levels everyone usually has at this minute."""
        body = await request.json()
        minute = float(body["clock"]) / 60
        wanted = [(str(c["champion"]), Role(c["role"])) for c in body["champions"]][:MOST_FIGHTERS]
        return {"loadouts": await run_in_threadpool(self._loadouts, wanted, minute)}

    def _loadouts(self, wanted: list[tuple[str, Role]], minute: float) -> list[Json]:
        ranked, items = self._workspace.ranked_builds(), self._workspace.items()

        def of(champion: str, role: Role) -> Json:
            try:
                owned = usual_items(ranked.usual(champion, role), minute, items)
            except OpGgError:
                # Nobody plays this champion here, so there is nothing usual about it.
                owned = ()
            return {"level": usual_level(role, minute), "items": owned}

        with ThreadPoolExecutor(QUESTIONS_AT_ONCE) as pool:
            return list(pool.map(lambda pair: of(*pair), wanted))

    def _load(self) -> FightJudge:
        """Kept between questions, because dragging a champion asks many of them."""
        file = self._workspace.fights_file
        version = file.stat().st_mtime if file.is_file() else 0.0
        if self._judge is None or self._judge[0] != version:
            judge = self._workspace.load_fights()
            if judge is None:
                raise FileNotFoundError("Press Learn fights first, on the Data page")
            self._judge = version, judge
        return self._judge[1]
