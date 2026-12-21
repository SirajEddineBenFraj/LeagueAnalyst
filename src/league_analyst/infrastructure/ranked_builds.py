"""Reads OP.GG's builds and tier lists into the project's own terms."""

from typing import Any

from league_analyst.domain.builds import Build, Choice, Opponent, RunePage
from league_analyst.domain.draft import Role
from league_analyst.infrastructure.opgg import OpGg, code_name

BEST_PLAYERS = "master_plus"
POSITIONS = {
    Role.TOP: "top",
    Role.JUNGLE: "jungle",
    Role.MID: "mid",
    Role.BOT: "adc",
    Role.SUPPORT: "support",
}
CHOICE = "{ids[],pick_rate,play,win}"
FIELDS = [
    *(f"data.{name}.{CHOICE}" for name in ("boots", "core_items", "starter_items")),
    *(f"data.{name}[].{CHOICE}" for name in ("fourth_items", "fifth_items", "sixth_items")),
    f"data.last_items[].{CHOICE}",
    f"data.summoner_spells.{CHOICE}",
    "data.runes.{pick_rate,play,win,primary_page_id,primary_rune_ids[],secondary_page_id,"
    "secondary_rune_ids[],stat_mod_ids[]}",
    "data.skills.{order[],pick_rate,play,win}",
    "data.skill_masteries.{ids[],pick_rate,play,win}",
    "data.strong_counters[].{champion_name,play,win_rate}",
    "data.weak_counters[].{champion_name,play,win_rate}",
    "data.summary.average_stats.{play,win_rate,pick_rate,ban_rate,tier,rank}",
]

type Json = dict[str, Any]


class RankedBuilds:
    def __init__(self, opgg: OpGg) -> None:
        self._opgg = opgg

    def usual(self, champion: str, role: Role) -> Build:
        """What Master players and above do. They are less than the top 1% of all players."""
        question = {
            "game_mode": "ranked",
            "champion": code_name(champion),
            "position": POSITIONS[role],
            "tier": BEST_PLAYERS,
            "desired_output_fields": FIELDS,
        }
        data = self._opgg.ask("lol_get_champion_analysis", question)["data"]
        slots = [data.get(f"{number}_items") for number in ("fourth", "fifth", "sixth")]
        return Build(
            slots=tuple(_choices(slot) for slot in slots),
            good_against=_opponents(data.get("strong_counters")),
            bad_against=_opponents(data.get("weak_counters"), flipped=True),
            against=None,
            source="Master and above",
            **_shared(champion, role, data),
        )

    def against(self, champion: str, role: Role, opponent: str) -> Build:
        """What changes in one lane matchup. Every rank counts, or there would be few games."""
        question = {
            "position": POSITIONS[role],
            "my_champion": code_name(champion),
            "opponent_champion": code_name(opponent),
        }
        data = self._opgg.ask("lol_get_lane_matchup_guide", question)["data"]
        shared = _shared(champion, role, data)
        games = sum(choice.games for choice in shared["starters"])
        won = sum(choice.won for choice in shared["starters"])
        slots = [entry["items"] for entry in data.get("single_items", []) if entry["depth"] > 3]
        return Build(
            slots=tuple(_choices(slot) for slot in slots),
            against=opponent,
            source="All ranks",
            lane_winner=data.get("lane_advantage_champion"),
            solo_kill_winner=data.get("lane_solo_kill_advantage_champion"),
            style=data.get("recommended_play_style"),
            tip=data.get("opponent_champion_tip"),
            **{**shared, "games": games, "win_rate": won / games if games else 0.0},
        )

    def tiers(self, role: Role) -> list[Json]:
        fields = "{ban_rate,champion,pick_rate,play,rank,rank_prev,tier,win_rate}"
        position = POSITIONS[role]
        question = {
            "position": position,
            "desired_output_fields": [f"data.positions.{position}[].{fields}"],
        }
        answer = self._opgg.ask("lol_list_lane_meta_champions", question)
        return list(answer["data"]["positions"][position])


def _shared(champion: str, role: Role, data: Json) -> Json:
    """The parts both answers have in common."""
    stats = data["summary"]["average_stats"]
    skills = _list(data.get("skills"))
    priority = _list(data.get("skill_masteries"))
    return {
        "champion": champion,
        "role": role,
        "games": stats["play"],
        "win_rate": stats["win_rate"],
        "starters": _choices(data.get("starter_items")),
        "boots": _choices(data.get("boots")),
        "cores": _choices(data.get("core_items")),
        "popular": _choices(data.get("last_items")),
        "spells": _choices(data.get("summoner_spells")),
        "runes": tuple(_runes(page) for page in _list(data.get("runes"))),
        "skills": tuple(skills[0]["order"]) if skills else (),
        "priority": tuple(priority[0]["ids"]) if priority else (),
    }


def _list(found: Json | list[Json] | None) -> list[Json]:
    """One answer gives only the best choice, and the other a list of them."""
    return [found] if isinstance(found, dict) else found or []


def _choices(found: Json | list[Json] | None) -> tuple[Choice, ...]:
    return tuple(
        Choice(tuple(entry["ids"]), entry["play"], entry["win"], entry["pick_rate"])
        for entry in _list(found)
    )


def _runes(page: Json) -> RunePage:
    return RunePage(
        primary=page["primary_page_id"],
        runes=tuple(page["primary_rune_ids"]),
        secondary=page["secondary_page_id"],
        secondary_runes=tuple(page["secondary_rune_ids"]),
        shards=tuple(page["stat_mod_ids"]),
        games=page["play"],
        won=page["win"],
    )


def _opponents(found: list[Json] | None, *, flipped: bool = False) -> tuple[Opponent, ...]:
    """The list of bad matchups gives the opponent's win rate, so that one is turned around."""
    return tuple(
        Opponent(
            entry["champion_name"],
            entry["play"],
            1 - entry["win_rate"] if flipped else entry["win_rate"],
        )
        for entry in found or []
    )
