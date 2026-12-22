import pytest

from league_analyst.domain.draft import Action, Draft, Role, Side, TeamDraft
from league_analyst.domain.draft_habits import DraftHabits, Tally
from tests.builders import match, simulated_season


@pytest.fixture(scope="module")
def habits() -> DraftHabits:
    found = DraftHabits()
    for game in simulated_season(600):
        found.learn(game)
    return found


def lineup(name: str, **picks: str) -> TeamDraft:
    players = {role: f"{name}-{role}" for role in Role}
    return TeamDraft(name, {Role(role): champion for role, champion in picks.items()}, players)


def test_a_team_is_expected_to_ban_what_it_always_bans(habits: DraftHabits) -> None:
    start = Draft(lineup("T0"), lineup("T5"))
    first = habits.guess(start, Side.BLUE, Action.BAN, [])[0]
    assert (first.champion, first.reason) == ("mid-7", "T0 ban it often")
    other = habits.guess(start, Side.RED, Action.BAN, [])
    assert first.chance > 2 * next((g.chance for g in other if g.champion == "mid-7"), 0)


def test_only_open_roles_and_free_champions_are_guessed(habits: DraftHabits) -> None:
    picked = {role.value: f"{role}-1" for role in Role if role is not Role.TOP}
    draft = Draft(lineup("T1", **picked), lineup("T2"))
    gone = [*picked.values(), "top-3"]
    guesses = habits.guess(draft, Side.BLUE, Action.PICK, gone)
    assert not {guess.champion for guess in guesses} & set(gone)
    assert all(guess.champion.startswith("top") for guess in guesses[:4])
    assert [g.chance for g in guesses] == sorted((g.chance for g in guesses), reverse=True)
    assert sum(guess.chance for guess in guesses) <= 1


def test_champions_that_are_always_picked_together_are_guessed_together() -> None:
    habits = DraftHabits()
    for game in simulated_season(300):
        habits.learn(game)
    before = habits.guess(Draft(lineup("A"), lineup("B")), Side.BLUE, Action.PICK, [])
    assert "Goes with" not in {guess.reason[:9] for guess in before}
    habits.together["bot-1|support-1"] = 300
    draft = Draft(lineup("A", bot="bot-1"), lineup("B"))
    first = habits.guess(draft, Side.BLUE, Action.PICK, ["bot-1"])[0]
    assert (first.champion, first.reason) == ("support-1", "Goes with bot-1")


def test_a_draft_without_its_order_teaches_nothing() -> None:
    habits = DraftHabits()
    habits.learn(match())
    assert habits.games == 0
    assert habits.guess(Draft(lineup("A"), lineup("B")), Side.BLUE, Action.BAN, []) == ()


def test_recent_choices_weigh_more_than_old_ones() -> None:
    tally = Tally()
    for champion in ("old", "old", "new", "new"):
        tally.add(champion, 0.5)
    shares = tally.shares(["old", "new"])
    assert shares["new"] == pytest.approx(0.8)
    assert Tally().shares(["a", "b"]) == {"a": 0.5, "b": 0.5}
