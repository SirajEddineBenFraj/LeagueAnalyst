"""What somebody plays in ranked games this season, for opponents without professional games."""

from league_analyst.domain.draft import Role
from league_analyst.domain.scouting import Pick, PlayerScout
from league_analyst.infrastructure.opgg import OpGg, OpGgError

FIELDS = [
    "data.summoner.most_champions.{play}",
    "data.summoner.most_champions.champion_stats[].{champion_name,play,win}",
]


class RankedPlayers:
    def __init__(self, opgg: OpGg) -> None:
        self._opgg = opgg

    def scout(self, riot_id: str, region: str, role: Role) -> PlayerScout | None:
        """`riot_id` is the name and the tag, like "Hide on bush#KR1". None when nobody has it."""
        name, _, tag = (part.strip() for part in riot_id.partition("#"))
        question = {"game_name": name, "tag_line": tag, "region": region}
        try:
            answer = self._opgg.ask(
                "lol_get_summoner_profile", question | {"desired_output_fields": FIELDS}
            )
            played = answer["data"]["summoner"]["most_champions"]
            pool = [
                Pick(champion["champion_name"], champion["play"], champion["win"])
                for champion in played["champion_stats"]
            ]
            return PlayerScout(name, role, played["play"], tuple(pool), None)
        except (OpGgError, KeyError, TypeError):
            return None
