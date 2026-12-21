from collections.abc import Sequence

import pytest

from league_analyst.domain.draft import Side
from league_analyst.domain.events import EventKind, find_events
from league_analyst.domain.fights import find_fights, find_presence
from league_analyst.domain.logistic import LogisticModel
from league_analyst.domain.minimap import Position
from league_analyst.domain.review import (
    ConversionRule,
    Finding,
    Game,
    LostLeadRule,
    NumbersRule,
    RiskRule,
    Rule,
    TradeRule,
    Verdict,
    review_game,
)
from league_analyst.domain.timeline import Snapshot, TeamState
from league_analyst.domain.win_probability import WinProbability

WIN = WinProbability(LogisticModel(0.0, (0.74,)))
BLUE, RED = Side.BLUE, Side.RED

type Change = dict[str, int]


def play(
    changes: dict[int, tuple[Change, Change]],
    seconds: int = 400,
    gold: tuple[int, int] = (30_000, 30_000),
    positions: Sequence[Position] = (),
) -> Game:
    """A game from 15:00 where the scoreboard changes only at the given seconds."""
    blue = {"gold": gold[0], "kills": 0, "towers": 0, "dragons": 0}
    red = blue | {"gold": gold[1]}
    timeline = []
    for second in range(0, seconds, 2):
        for total, change in zip((blue, red), changes.get(second, ({}, {})), strict=True):
            for name, gain in change.items():
                total[name] += gain
        states = TeamState(**blue), TeamState(**red)
        timeline.append(Snapshot(1000.0 + second, 900 + second, *states, tuple(positions)))
    return Game.from_timeline(timeline, WIN)


def crowd(blue: int, red: int, blue_away: int = 0, red_away: int = 0) -> list[Position]:
    """Champions fighting at Baron, and others far away in the bottom lane."""
    groups = [(BLUE, blue, 0.33), (RED, red, 0.33), (BLUE, blue_away, 0.9), (RED, red_away, 0.9)]
    return [
        Position(f"{side}-{place}-{n}", side, place, 0.28 if place < 0.5 else 0.88)
        for side, count, place in groups
        for n in range(count)
    ]


def review(rule: Rule, game: Game) -> dict[Side, Finding]:
    return {finding.side: finding for finding in review_game(game, [rule])}


def test_events_name_the_team_that_got_them() -> None:
    game = play({100: ({"kills": 2}, {"towers": 1})})
    assert [(e.kind, e.side, e.count, e.clock) for e in find_events(game.timeline)] == [
        (EventKind.KILL, BLUE, 2, 1000),
        (EventKind.TOWER, RED, 1, 1000),
    ]


def test_kills_close_together_are_one_fight() -> None:
    game = play({100: ({"kills": 1}, {}), 110: ({}, {"kills": 2}), 200: ({"kills": 1}, {})})
    first, second = find_fights(game.events)
    assert (first.kills, first.winner) == ({BLUE: 1, RED: 2}, RED)
    assert second.winner is BLUE


def test_nobody_is_at_a_fight_when_the_teams_are_apart() -> None:
    assert find_presence(crowd(3, 0, red_away=3)) is None
    assert find_presence([]) is None


def test_walking_into_more_enemies_is_questionable_even_if_it_works() -> None:
    crowded = crowd(2, 4, blue_away=3, red_away=1)
    found = review(NumbersRule(), play({100: ({"kills": 2}, {})}, positions=crowded))
    assert found[BLUE].verdict is Verdict.QUESTIONABLE
    assert found[BLUE].title == "Fought outnumbered near Baron pit"
    assert "2 of them were there, against at least 4. It worked out" in found[BLUE].reason
    assert found[RED].verdict is Verdict.GOOD


def test_no_claim_when_unseen_teammates_could_have_been_there() -> None:
    crowded = crowd(2, 4, blue_away=1, red_away=1)
    assert review(NumbersRule(), play({100: ({}, {"kills": 2})}, positions=crowded)) == {}


def test_a_won_fight_should_lead_somewhere() -> None:
    fight = {100: ({"kills": 3}, {"kills": 1})}
    wasted = review(ConversionRule(), play(fight))
    assert wasted[BLUE].verdict is Verdict.QUESTIONABLE
    assert wasted[BLUE].title == "Won a 3-1 fight but took nothing"
    converted = review(ConversionRule(), play(fight | {150: ({"towers": 2, "dragons": 1}, {})}))
    assert converted[BLUE].verdict is Verdict.GOOD
    assert converted[BLUE].title == "Turned a 3-1 fight into 2 towers and 1 dragon"


def test_an_objective_just_before_the_fight_counts() -> None:
    game = play({180: ({"dragons": 1}, {}), 200: ({"kills": 3}, {"kills": 1})})
    assert review(ConversionRule(), game)[BLUE].title == "Turned a 3-1 fight into 1 dragon"


def test_the_fight_that_ends_the_game_is_not_a_wasted_one() -> None:
    assert review(ConversionRule(), play({380: ({"kills": 4}, {})})) == {}


@pytest.mark.parametrize(("lead", "flagged"), [(5000, True), (0, False), (-5000, False)])
def test_losing_a_fight_you_did_not_need(lead: int, flagged: bool) -> None:
    game = play({100: ({}, {"kills": 3, "gold": 2500})}, gold=(30_000 + lead, 30_000))
    found = review(RiskRule(), game)
    assert (BLUE in found) is flagged
    if flagged:
        assert "of the time to be worth it" in found[BLUE].reason


def test_a_lead_that_slips_away_is_found_once() -> None:
    game = play(
        {100: ({}, {"kills": 3, "gold": 3000}), 160: ({}, {"towers": 1, "gold": 2000})},
        gold=(35_000, 30_000),
    )
    findings = review_game(game, [LostLeadRule()])
    assert len(findings) == 1
    assert findings[0].side is BLUE
    assert findings[0].swing < -0.15
    assert "3 kills, 1 tower, 5.0k gold" in findings[0].reason


def test_a_trade_is_credited_to_the_team_that_answered() -> None:
    found = review(TradeRule(), play({100: ({}, {"dragons": 1}), 130: ({"towers": 1}, {})}))
    assert found[BLUE].title == "Traded 1 dragon for 1 tower"
    assert RED not in found
    assert review(TradeRule(), play({100: ({}, {"dragons": 1}), 200: ({"towers": 1}, {})})) == {}


def test_a_quiet_game_has_nothing_to_report() -> None:
    assert review_game(play({})) == ()


def test_win_probability_is_shared_between_the_teams() -> None:
    snapshot = play({}, gold=(35_000, 30_000)).timeline[0]
    assert WIN.of(BLUE, snapshot) > 0.9
    assert WIN.of(BLUE, snapshot) + WIN.of(RED, snapshot) == pytest.approx(1)
