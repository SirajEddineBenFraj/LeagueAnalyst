from dataclasses import replace

import pytest

from league_analyst.domain.hud import HudReading, TeamReading
from league_analyst.domain.timeline import NoGameFoundError, build_timeline, snapshot_at

STEP = 2


def reading(video: float, clock: int | None, gold: int | None = None) -> HudReading:
    if gold is None and clock is not None:
        gold = 2500 + clock * 10
    team = TeamReading(gold=gold, kills=(clock or 0) // 60, towers=0, dragons=0)
    return HudReading(video, clock, team, team)


def play(video_start: int, clock_start: int, seconds: int) -> list[HudReading]:
    return [reading(video_start + s, clock_start + s) for s in range(0, seconds, STEP)]


def clocks(readings: list[HudReading]) -> list[int]:
    return [snapshot.clock for snapshot in build_timeline(readings)]


def test_skips_the_draft_and_starts_with_the_game() -> None:
    draft = [reading(second, None) for second in range(0, 100, STEP)]
    timeline = build_timeline(draft + play(100, 0, 60))
    assert timeline[0].video_second == 100
    assert timeline[0].clock == 0
    assert len(timeline) == 30


def test_ignores_a_replay_that_shows_an_earlier_clock() -> None:
    before, replay, after = play(0, 300, 60), play(60, 320, 20), play(80, 380, 60)
    assert clocks(before + replay + after) == clocks(before + after)


def test_ignores_a_pause() -> None:
    before, after = play(0, 300, 60), play(160, 360, 60)
    pause = [reading(second, 358) for second in range(60, 160, STEP)]
    assert clocks(before + pause + after) == [*range(300, 420, STEP)]


@pytest.mark.parametrize("wrong", [83 * 60, 5])
def test_ignores_misread_clocks(wrong: int) -> None:
    readings = play(0, 300, 120)
    readings[20] = replace(readings[20], clock=wrong)
    readings[21] = replace(readings[21], clock=wrong + STEP)
    assert len(clocks(readings)) == len(readings) - 2


@pytest.mark.parametrize("wrong", [9_900, 90_000, 0, None])
def test_repairs_misread_gold(wrong: int | None) -> None:
    readings = play(0, 300, 120)
    readings[30] = replace(readings[30], blue=replace(readings[30].blue, gold=wrong))
    timeline = build_timeline(readings)
    assert timeline[30].blue.gold == timeline[29].blue.gold
    assert timeline[31].blue.gold == timeline[31].red.gold


def test_a_misread_final_score_does_not_stick() -> None:
    readings = play(0, 300, 120)
    readings[-1] = replace(readings[-1], blue=replace(readings[-1].blue, gold=99_000))
    assert build_timeline(readings)[-1].blue.gold < 10_000


def test_picks_one_game_out_of_a_series() -> None:
    assert clocks(play(0, 0, 60) + play(200, 0, 120)) == [*range(0, 120, STEP)]


def test_says_so_when_there_is_no_game() -> None:
    with pytest.raises(NoGameFoundError, match="layout"):
        build_timeline([reading(second, None) for second in range(10)])


def test_finds_the_state_at_a_moment() -> None:
    timeline = build_timeline(play(0, 300, 60))
    assert snapshot_at(timeline, 311).clock == 310
    assert snapshot_at(timeline, 0).clock == 300
