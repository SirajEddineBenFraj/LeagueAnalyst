from unittest.mock import Mock

from league_analyst.domain.draft import Role
from league_analyst.infrastructure.opgg import OpGgError
from league_analyst.infrastructure.ranked_players import RankedPlayers

STATS = [{"champion_name": "Yone", "play": 63, "win": 31}]
ANSWER = {"data": {"summoner": {"most_champions": {"play": 819, "champion_stats": STATS}}}}


def test_reads_a_ranked_pool() -> None:
    opgg = Mock()
    opgg.ask.return_value = ANSWER
    found = RankedPlayers(opgg).scout("Some One #KR1", "KR", Role.MID)
    assert found is not None
    assert (found.name, found.games, found.pool[0].won) == ("Some One", 819, 31)
    asked = opgg.ask.call_args.args[1]
    assert (asked["game_name"], asked["tag_line"], asked["region"]) == ("Some One", "KR1", "KR")


def test_unknown_players_and_players_without_games_are_left_out() -> None:
    opgg = Mock()
    opgg.ask.side_effect = OpGgError("no")
    assert RankedPlayers(opgg).scout("Nobody#0000", "KR", Role.MID) is None
    opgg.ask.side_effect = None
    opgg.ask.return_value = {"data": {"summoner": {"most_champions": None}}}
    assert RankedPlayers(opgg).scout("New#0000", "KR", Role.MID) is None
