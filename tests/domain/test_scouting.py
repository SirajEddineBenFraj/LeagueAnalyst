from dataclasses import replace
from datetime import timedelta

import pytest

from league_analyst.domain.draft import Draft, Role, Side, TeamDraft
from league_analyst.domain.prep import Play, Prep, Slide
from league_analyst.domain.pro_games import LaneLead, ProGame
from league_analyst.domain.scouting import TeamScout, Tone, find_risks, matchup_table, scout
from tests.builders import START
from tests.domain.test_pro_games import game

US = {role: f"Us {role}" for role in Role}
THEM = {role: f"Them {role}" for role in Role}


def played(
    number: int, *, blue: bool = True, won: bool = True, top: str = "Gnar", lead: int = 0
) -> ProGame:
    """A game of Us, on either side. `lead` is our gold at 15 minutes, all of it from top."""
    ours = TeamDraft("Us", {r: top if r is Role.TOP else f"U-{r}" for r in Role}, US)
    theirs = TeamDraft("Them", {role: f"T-{role}" for role in Role}, THEM)
    side = Side.BLUE if blue else Side.RED
    sign = 1 if blue else -1
    lanes = {r: LaneLead((0, sign * lead if r is Role.TOP else 0), (0, 0), (0, 0)) for r in Role}
    return replace(
        game(1, Draft(ours, theirs) if blue else Draft(theirs, ours)),
        game_id=f"G{number}",
        played_at=START + timedelta(hours=number),
        winner=side if won else side.opponent,
        bans={side: ("Poppy",), side.opponent: ("Vi",)},
        lanes=lanes,
        pick_order={side: ("U-mid",)},
        firsts={"dragon": side},
    )


def of(games: list[ProGame]) -> TeamScout:
    found = scout("Us", games)
    assert found is not None
    return found


def texts(found: TeamScout, tone: Tone) -> str:
    return " ".join(insight.text for insight in found.insights if insight.tone is tone)


def test_counts_the_same_from_both_sides() -> None:
    found = of([played(1), played(2, blue=False, won=False), played(3, blue=False, lead=2000)])
    assert (found.record.games, found.record.won, found.form) == (3, 2, (True, False, True))
    assert found.sides[Side.RED].games == 2
    assert found.bans == (("Poppy", 3),)
    assert found.banned_against == (("Vi", 3),)
    assert found.first_picks == (("U-mid", 3),)
    assert found.firsts == {"dragon": 1}
    assert (found.ahead.games, found.behind.games) == (1, 0)
    assert found.game_ids[0] == "G3"
    assert scout("Nobody", [played(1)]) is None


def test_names_the_worse_side_and_the_weak_lane() -> None:
    games = [played(n, blue=n % 2 == 0, won=n % 2 == 0, lead=-300) for n in range(40)]
    found = of(games)
    weak = texts(found, Tone.WEAKNESS)
    assert "100% on blue side and 0% on red. Send them to red" in weak
    assert "Us top is 300 gold behind" in weak
    assert "first dragon in 100% of games" in texts(found, Tone.STRENGTH)
    assert found.insights[0].tone is Tone.WEAKNESS


def test_a_few_games_say_nothing() -> None:
    assert of([played(1), played(2, blue=False, won=False)]).insights == ()


def test_targets_are_played_often_and_won() -> None:
    games = [played(n, top="Gnar", won=n % 5 > 0) for n in range(20)]
    games += [played(n, top="Jax", won=False) for n in range(20, 26)]
    found = of(games)
    top = next(player for player in found.players if player.role is Role.TOP)
    assert [(pick.champion, pick.games, pick.won) for pick in top.pool] == [
        ("Gnar", 20, 16),
        ("Jax", 6, 0),
    ]
    order = [target.champion for target in found.targets if target.role is Role.TOP]
    assert order[0] == "Gnar"


def test_a_ban_is_a_habit_only_when_others_do_it_less() -> None:
    ours = [played(n) for n in range(12)]
    others = [replace(game(1), game_id=f"O{n}", played_at=START) for n in range(60)]
    assert "They ban Poppy in 100%" in texts(of([*ours, *others]), Tone.HABIT)
    same = [replace(o, bans=dict.fromkeys(Side, ("Poppy",))) for o in others]
    assert "They ban Poppy" not in texts(of([*ours, *same]), Tone.HABIT)


def test_the_matchup_table_has_both_points_of_view() -> None:
    table = matchup_table([played(1), played(2, blue=False), played(3, won=False)])
    assert (table[Role.TOP, "Gnar", "T-top"].games, table[Role.TOP, "Gnar", "T-top"].won) == (3, 2)
    assert table[Role.TOP, "T-top", "Gnar"].won == 1


def test_preps_and_plays_are_checked() -> None:
    with pytest.raises(ValueError, match="best of"):
        Prep("Them", best_of=2)
    with pytest.raises(ValueError, match="letters"):
        Prep("T" * 200)
    with pytest.raises(ValueError, match="steps"):
        Play("Dragon", slides=())
    assert Play("Dragon", (Slide(),)).slides[0].marks == ()


def test_warns_only_about_matchups_that_are_clearly_lost() -> None:
    games = [played(n, won=n % 3 == 0) for n in range(30)]
    them = scout("Them", games)
    assert them is not None
    (risk,) = find_risks(them.players, {Role.TOP: ["Gnar", "Jax"]}, matchup_table(games))
    assert (risk.mine, risk.theirs, risk.played, risk.record.won) == ("Gnar", "T-top", 30, 10)
    assert find_risks(them.players, {Role.TOP: ["Gnar"]}, matchup_table(games[:9])) == []
