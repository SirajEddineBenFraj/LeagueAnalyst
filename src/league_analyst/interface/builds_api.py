"""The parts of the app about builds, reset plans, and tier lists."""

from typing import Any

from pydantic import TypeAdapter
from starlette.concurrency import run_in_threadpool
from starlette.requests import Request
from starlette.routing import Route

from league_analyst.domain.builds import Build, adapt, plan_purchase, thresholds
from league_analyst.domain.draft import Role
from league_analyst.domain.item_gains import ItemGains
from league_analyst.domain.tiers import rank_champions, rank_duos, rank_items, recent
from league_analyst.infrastructure.opgg import OpGgError
from league_analyst.interface.answers import answer
from league_analyst.interface.workspace import Workspace

MOST_GOLD = 20_000

type Json = dict[str, Any]


class BuildsApi:
    def __init__(self, workspace: Workspace) -> None:
        self._workspace = workspace
        self._library = workspace.pro_library()

    @property
    def routes(self) -> list[Route]:
        return [
            Route("/api/items", answer(self.items)),
            Route("/api/builds", answer(self.build), methods=["POST"]),
            Route("/api/builds/pro/{champion}", answer(self.pro)),
            Route("/api/items/gains", answer(self.gains), methods=["POST"]),
            Route("/api/purchase", answer(self.purchase), methods=["POST"]),
            Route("/api/tiers/{kind}", answer(self.tiers)),
        ]

    async def items(self, request: Request) -> Json:
        items = await run_in_threadpool(self._workspace.items)
        return {
            "items": {
                str(number): {
                    "name": item.name,
                    "cost": item.cost,
                    "parts": item.parts,
                    "finished": item.is_finished,
                    "boots": item.is_boots,
                }
                for number, item in items.items()
            }
        }

    async def build(self, request: Request) -> Json:
        body = await request.json()
        role, champion = Role(body["role"]), str(body["champion"])
        opponent = str(body["against"]) if body.get("against") else None
        enemies = [str(enemy) for enemy in body.get("enemies", [])] or [opponent or ""]
        return await run_in_threadpool(self._build, champion, role, opponent, enemies)

    def _build(self, champion: str, role: Role, opponent: str | None, enemies: list[str]) -> Json:
        ranked = self._workspace.ranked_builds()
        usual = ranked.usual(champion, role)
        matchup = None
        if opponent and opponent != champion:
            try:
                matchup = ranked.against(champion, role, opponent)
            except OpGgError:
                # Rare matchups have no page of their own.
                matchup = None
        damage = self._workspace.catalog().damage()
        kinds = [(enemy, damage.get(enemy)) for enemy in enemies if enemy]
        items = self._workspace.items()
        changes = adapt(usual, matchup, kinds, items)
        build = TypeAdapter(Build)
        return {
            "usual": build.dump_python(usual, mode="json"),
            "matchup": build.dump_python(matchup, mode="json") if matchup else None,
            "changes": [{"item": change.item, "why": change.why} for change in changes],
        }

    async def gains(self, request: Request) -> Json:
        body = await request.json()
        role, champion = Role(body["role"]), str(body["champion"])
        opponent = str(body["against"]) if body.get("against") else None
        ranked = self._workspace.ranked_builds()
        found = await run_in_threadpool(ranked.gains, champion, role, opponent)
        return dict(TypeAdapter(ItemGains).dump_python(found, mode="json"))

    async def pro(self, request: Request) -> Json:
        champion = request.path_params["champion"]
        builds = await run_in_threadpool(lambda: self._workspace.pro_builds().of(champion))
        return {
            "builds": [
                {
                    "role": build.role,
                    "player": build.player,
                    "team": build.team,
                    "against": build.against,
                    "playedAt": build.played_at,
                    "won": build.won,
                    "keystone": build.keystone,
                    "items": build.items,
                }
                for build in builds
            ]
        }

    async def purchase(self, request: Request) -> Json:
        body = await request.json()
        targets, owned = ([int(item) for item in body[name]] for name in ("targets", "owned"))
        gold = max(0, min(int(body["gold"]), MOST_GOLD))
        items = await run_in_threadpool(self._workspace.items)
        plan = plan_purchase(targets, owned, gold, items)
        return {
            "buys": plan.buys,
            "spent": plan.spent,
            "left": plan.left,
            "towards": plan.towards,
            "missing": plan.missing,
            "thresholds": [
                {"gold": step.gold, "item": step.item}
                for step in (thresholds(plan.towards, owned, items) if plan.towards else ())
            ],
        }

    async def tiers(self, request: Request) -> Json:
        return {"tiers": await run_in_threadpool(self._tiers, request.path_params["kind"])}

    def _tiers(self, kind: str) -> list[Json]:
        if kind == "ranked":
            ranked = self._workspace.ranked_builds()
            return [
                {
                    "names": [entry["champion"]],
                    "role": role,
                    "games": entry["play"],
                    "winRate": entry["win_rate"],
                    "tier": "SABCD"[min(max(entry["tier"], 1), 5) - 1],
                    "presence": entry["pick_rate"] + entry["ban_rate"],
                    "moved": entry["rank_prev"] - entry["rank"],
                }
                for role in Role
                for entry in ranked.tiers(role)
            ]
        if kind == "items":
            found = rank_items(self._workspace.pro_builds().finished_items())
        elif kind in ("pro", "duos"):
            games = recent(self._library.games())
            found = rank_champions(games) if kind == "pro" else rank_duos(games)
        else:
            raise ValueError("There is no such tier list")
        return [
            {
                "names": entry.names,
                "role": entry.role,
                "partnerRole": entry.partner_role,
                "games": entry.games,
                "winRate": entry.won / entry.games,
                "tier": entry.tier,
                "presence": entry.presence,
            }
            for entry in found
        ]
