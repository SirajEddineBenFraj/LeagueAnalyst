import pytest

from league_analyst.domain.draft import Draft, Role, TeamDraft
from league_analyst.domain.draft_history import DraftHistory
from tests.builders import draft, match, simulated_season, team


def test_a_team_needs_all_five_roles() -> None:
    with pytest.raises(ValueError, match="five roles"):
        TeamDraft("Solo", {Role.TOP: "Gnar"})


def test_a_champion_cannot_be_picked_twice() -> None:
    with pytest.raises(ValueError, match="only be picked once"):
        Draft(team(), team("Red Team", "B"))


def test_unknown_champions_have_no_edge() -> None:
    history = DraftHistory()
    assert history.champion("Gnar").value == 0
    assert history.features(draft()).as_row() == (0, 0, 0, 0)


def test_two_wins_are_not_read_as_a_hundred_percent() -> None:
    history = DraftHistory()
    for game in range(2):
        history.learn(match(game))
    edge = history.champion("B-top")
    assert edge.games == 2
    assert 0 < edge.value < 0.05


def test_matchups_mirror_each_other() -> None:
    history = DraftHistory()
    for game in range(5):
        history.learn(match(game))
    ours = history.matchup(Role.MID, "B-mid", "R-mid").value
    theirs = history.matchup(Role.MID, "R-mid", "B-mid").value
    assert ours == pytest.approx(-theirs)


def test_a_real_duo_and_the_stronger_teams_stand_out() -> None:
    history = DraftHistory()
    for game in simulated_season(4000):
        history.learn(game)
    duo = history.synergy("support-0", "bot-0").value
    others = [history.synergy(f"bot-{i}", f"support-{i}").value for i in range(1, 8)]
    assert duo > 0.05
    assert duo > 2 * max(others)
    ratings = [history.ratings[f"T{number}"] for number in range(10)]
    assert sum(ratings[:5]) > sum(ratings[5:]) + 2
