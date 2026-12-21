import pytest

from league_analyst.domain.draft import Action, Role, Side, draft_order
from league_analyst.domain.draft_history import DraftHistory
from league_analyst.domain.draft_room import DraftRoom, Teams
from league_analyst.domain.logistic import LogisticModel
from tests.builders import simulated_season

TEAMS = Teams({Side.BLUE: "T0", Side.RED: "T1"})


@pytest.fixture(scope="module")
def room() -> DraftRoom:
    history = DraftHistory()
    for match in simulated_season(1500):
        history.learn(match)
    return DraftRoom(history, LogisticModel(0.1, (0.3, 0.2, 0.1, 0.0, 3.0, 1.0, 1.0)))


BANS = ["top-7", "mid-7", "bot-7", "jungle-7", "top-6", "support-7"]
PICKS = ["mid-1", "bot-2", "jungle-2", "top-1", "bot-0", "mid-2"]


def test_the_tournament_order() -> None:
    order = draft_order(Side.RED)
    assert len(order) == 20
    assert order[0] == (Action.BAN, Side.RED)
    assert [side for action, side in order if action is Action.PICK][:6] == [
        Side.RED,
        Side.BLUE,
        Side.BLUE,
        Side.RED,
        Side.RED,
        Side.BLUE,
    ]


def test_every_ban_and_pick_has_its_own_step(room: DraftRoom) -> None:
    view = room.view(TEAMS, [*BANS, *PICKS])
    assert len(view.steps) == 13
    assert (view.next_action, view.next_side) == (Action.BAN, Side.RED)
    assert view.draft.blue.picks == {Role.TOP: "top-1", Role.MID: "mid-1", Role.BOT: "bot-0"}
    total = view.steps[0].blue_chance
    for step in view.steps[1:]:
        assert step.move is not None
        total += step.change if step.move.side is Side.BLUE else -step.change
    assert total == pytest.approx(view.steps[-1].blue_chance)


def test_suggestions_are_open_and_best_first(room: DraftRoom) -> None:
    view = room.view(TEAMS, [*BANS, *PICKS])
    gains = [option.gain for option in view.suggestions]
    assert gains == sorted(gains, reverse=True)
    assert not {option.champion for option in view.suggestions} & {*BANS, *PICKS}


def test_picking_the_best_suggestion_delivers_its_gain(room: DraftRoom) -> None:
    best = room.view(TEAMS, BANS).suggestions[0]
    after = room.view(TEAMS, [*BANS, best.champion])
    assert after.steps[-1].change == pytest.approx(best.gain)


@pytest.mark.parametrize("champions", [["mid-1", "mid-1"], ["mid-3"]])
def test_used_champions_are_refused(room: DraftRoom, champions: list[str]) -> None:
    fearless = Teams(TEAMS.names, unavailable=("mid-3",))
    with pytest.raises(ValueError, match="only be banned or picked once"):
        room.view(fearless, champions)


def test_a_finished_draft_has_no_next_move(room: DraftRoom) -> None:
    second_bans = ["mid-6", "mid-5", "jungle-6", "jungle-5"]
    rest = ["support-3", "support-2", "jungle-1", "top-2"]
    view = room.view(TEAMS, [*BANS, *PICKS, *second_bans, *rest])
    assert view.next_action is None
    assert view.suggestions == ()
    view.draft.require_complete()
