import random
from dataclasses import replace

from league_analyst.domain.draft import Draft, Role, Side, TeamDraft
from league_analyst.domain.draft_timing import TimingHistory
from league_analyst.domain.match import Match
from tests.builders import match, simulated_season


def season(games: int, seed: int) -> list[Match]:
    """Whoever has "mid-1" wins the long games and loses the short ones."""
    chance = random.Random(seed)
    found = []
    for game in simulated_season(games, seed):
        minutes = chance.uniform(20, 45)
        sides = [side for side in Side if game.draft.side(side).picks[Role.MID] == "mid-1"]
        late = minutes > 31 if chance.random() < 0.85 else minutes <= 31
        won = (sides[0] is Side.BLUE) == late if sides else chance.random() < 0.5
        found.append(replace(game, minutes=minutes, blue_won=won))
    return found


def test_finds_the_champion_that_wins_late_and_proves_it_on_unseen_games() -> None:
    timing = TimingHistory()
    seen, unseen = season(1500, 1), season(700, 2)
    for game in seen:
        timing.learn(game, 0.5)
    timing.check(seen, unseen)
    assert max(timing.late, key=timing.of) == "mid-1"
    assert timing.checks[0].won < 0.35
    assert timing.checks[-1].won > 0.65

    picks = {role: f"{role}-3" for role in Role}
    other = {role: f"{role}-4" for role in Role}
    draft = Draft(TeamDraft("A", other), TeamDraft("B", picks | {Role.MID: "mid-1"}))
    verdict = timing.judge(draft)
    assert verdict is not None
    assert (verdict.side, verdict.champions[0]) == (Side.RED, "mid-1")


def test_says_nothing_about_drafts_it_cannot_tell_apart() -> None:
    timing = TimingHistory()
    assert timing.judge(match().draft) is None
    timing.learn(match(), 0.5)
    assert not timing.late
