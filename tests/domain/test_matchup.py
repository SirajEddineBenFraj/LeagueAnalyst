from dataclasses import replace

from league_analyst.domain.draft import Role, Side
from league_analyst.domain.jungle import (
    ClearStep,
    JungleGame,
    LanerState,
    Move,
    explain_clear,
    explain_gank,
    lane_at,
    nearest_camp,
    study_clears,
)
from league_analyst.domain.matchup import (
    Buy,
    LaneGame,
    LaneKill,
    LaneMinute,
    Laner,
    count_up,
    lessons,
    study,
)
from league_analyst.domain.pro_games import LaneLead


def lane(
    *, won: bool = True, six: tuple[int, int] = (400, 420), swing: int = 200, solo: bool = True
) -> LaneGame:
    """I gain gold between minutes 6 and 9, and nothing before or after."""

    def laner(name: str, level_six: int) -> Laner:
        return Laner(name, f"{name} player", {2: 90, 6: level_six}, 200, (Buy(700, 1),))

    gold = [0] * 7 + [swing // 3, 2 * swing // 3] + [swing] * 7
    return LaneGame(
        role=Role.TOP,
        side=Side.BLUE,
        won=won,
        me=laner("Gnar", six[0]),
        them=laner("Jax", six[1]),
        minutes=tuple(LaneMinute(m, g, 0, 0, 1, 1, 1.0, 1.0) for m, g in enumerate(gold)),
        kills=(LaneKill(450, mine=True, alone=solo, killers=("Gnar",), my_level=6, their_level=6),),
    )


def lead(gold: int) -> LaneLead:
    return LaneLead((gold // 2, gold), (gold // 50, gold // 25), (0, 0))


def test_every_game_counts_towards_the_numbers() -> None:
    games = [(True, lead(1500))] * 18 + [(False, lead(1500))] * 2 + [(False, lead(-1500))] * 20
    numbers = count_up([*games, (True, None)])
    assert (numbers.games, numbers.won, numbers.timed) == (41, 19, 40)
    assert [(band.games, band.won) for band in numbers.bands] == [
        (20, 0), (0, 0), (0, 0), (0, 0), (20, 18),
    ]  # fmt: skip
    assert numbers.gold == (0, 0)


def test_an_even_lane_is_not_called_won_or_lost() -> None:
    even = count_up([(True, lead(400)), (False, lead(-380))] * 50)
    unknown = count_up([(True, lead(1400)), (False, lead(-1380))] * 5)
    ahead = count_up([(True, lead(400)), (False, lead(380))] * 10)
    nothing = study([])
    assert "execution decides" in lessons(even, nothing, "Gnar", "Jax")[0]
    assert not any("execution" in lesson for lesson in lessons(unknown, nothing, "Gnar", "Jax"))
    assert "390 gold and 16 CS ahead" in lessons(ahead, nothing, "Gnar", "Jax")[0]


def test_finds_the_minutes_and_levels_that_most_games_agree_on() -> None:
    watched = study([lane() for _ in range(6)])
    (best,) = watched.stretches
    assert (best.start, best.end, best.gold) == (6, 9, 200)
    text = " ".join(lessons(count_up([]), watched, "Gnar", "Jax"))
    assert "Minutes 6 to 9 favour Gnar" in text
    assert "Level 6: you usually get there first, at 6:40 against 7:00" in text
    assert "Level 2" not in text
    assert "6 for Gnar, 0 for Jax" in text


def test_a_pattern_needs_most_games_to_agree() -> None:
    mixed = study([lane(six=(400, 420)), lane(six=(420, 400), swing=-200)] * 3)
    assert mixed.stretches == ()
    assert not any("Level 6" in lesson for lesson in lessons(count_up([]), mixed, "Gnar", "Jax"))


def test_too_few_games_teach_nothing() -> None:
    watched = study([lane(solo=False)] * 2)
    assert lessons(count_up([(True, lead(2000))]), watched, "Gnar", "Jax") == ()


def test_knows_camps_and_lanes() -> None:
    assert nearest_camp(0.26, 0.47) == "blue side Blue buff"
    assert nearest_camp(0.05, 0.95) is None
    assert lane_at(0.08, 0.3) is Role.TOP
    assert lane_at(0.5, 0.5) is Role.MID
    assert lane_at(0.92, 0.6) is Role.BOT
    assert lane_at(0.05, 0.95) is None
    assert lane_at(0.7, 0.7) is None


def test_a_gank_lists_only_what_was_true() -> None:
    victim = LanerState("Jax", Role.TOP, Side.RED, 3, 0.4, 0.1, 0.6)
    ally = LanerState("Gnar", Role.TOP, Side.BLUE, 4, 0.9, 0.1, 0.7)
    helpers = {"Gnar": Role.TOP, "Ahri": Role.MID}
    reasons = explain_gank(victim, ally, 4, helpers)
    assert reasons == (
        "Jax was past the middle of the lane, far from a tower",
        "it was level 4 against level 3",
        "Jax was already down to 40% health",
        "Gnar had won the trade before it",
        "Ahri came along",
    )
    calm = LanerState("Jax", Role.TOP, Side.RED, 4, None, 0.25, 0.08)
    assert explain_gank(calm, ally, 4, {"Gnar": Role.TOP}) == ()


def jungle_game(camps: int = 6) -> JungleGame:
    steps = (
        ClearStep(60, "blue side Red buff", 0.52, 0.73, 0, 1),
        ClearStep(180, "top Scuttle Crab", 0.3, 0.35, camps, 4),
    )
    gank = Move(200, "Killed Jax", "top lane", True, (), Role.TOP)
    return JungleGame("Vi", "Player", Side.BLUE, True, {4: 165}, steps, (gank,))


def test_links_the_clear_to_the_gank_after_it() -> None:
    assert explain_clear(jungle_game()) == (
        "A full clear: 6 camps by 3:00",
        "Started on the other side, so the clear ended near top for a gank",
    )
    assert "Only 4 camps by 3:00" in explain_clear(jungle_game(4))[0]


def test_gives_clears_from_before_2026_their_later_timers() -> None:
    later = ClearStep(240, None, 0.5, 0.5, 7, 4)
    old = replace(jungle_game(4), levels={2: 104}, clear=(*jungle_game(4).clear, later))
    assert explain_clear(old)[0] == "A full clear: 7 camps by 4:00"


def test_sums_up_how_a_champion_clears() -> None:
    clears = study_clears([jungle_game(), jungle_game(4)])
    assert clears is not None
    assert clears.starts == {"Red buff": 2}
    assert (clears.camps, clears.level_four, clears.first_gank) == (5, 165, 200)
    assert clears.lanes == {Role.TOP: 2}
    assert study_clears([]) is None
