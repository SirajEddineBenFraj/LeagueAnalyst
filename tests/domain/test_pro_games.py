from dataclasses import replace

import pytest

from league_analyst.domain.draft import Draft, Role, Side, TeamDraft
from league_analyst.domain.pro_games import ProGame, find_similar, search
from league_analyst.domain.vod import Pause, find_vod, parse_link
from tests.builders import START, draft, team


def game(number: int = 0, picks: Draft | None = None, winner: Side = Side.BLUE) -> ProGame:
    kills = {Side.BLUE: 10, Side.RED: 5}
    bans: dict[Side, tuple[str, ...]] = dict.fromkeys(Side, ())
    played = START.replace(day=1 + number)
    return ProGame(
        f"G{number}", played, "LCK", "16.24", 1, picks or draft(), bans, winner, 1800, kills
    )


def test_finds_the_same_draft_on_either_side() -> None:
    mirrored = Draft(team("Other", "R"), team("Them", "B"))
    (best, *_) = find_similar([game(1, mirrored)], team(), team("Enemy", "R"))
    assert best.side is Side.RED
    assert not best.won
    assert len(best.allies) == len(best.enemies) == 5


def test_a_champion_in_another_role_counts_for_less() -> None:
    swapped = dict(team().picks)
    swapped[Role.TOP], swapped[Role.MID] = swapped[Role.MID], swapped[Role.TOP]
    flexed = game(1, Draft(TeamDraft("Flex", swapped), team("Red Team", "R")))
    found = find_similar([flexed, game(2)], team(), team("Enemy", "R"))
    assert [similar.game.game_id for similar in found] == ["G2", "G1"]
    assert found[0].score - found[1].score == pytest.approx(1.0)


def test_one_shared_champion_is_not_similar() -> None:
    mine = TeamDraft("Mine", {Role.TOP: "B-top", Role.MID: "Someone else"})
    assert find_similar([game()], mine, TeamDraft("Theirs", {})) == []


def test_search_wants_every_word_and_shows_the_newest_first() -> None:
    games = [game(1), game(3), replace(game(2), league="LEC")]
    assert [found.game_id for found in search(games, "lck red b-top", 10)] == ["G3", "G1"]
    assert search(games, "lck lec", 10) == []


@pytest.mark.parametrize(
    ("link", "expected"),
    [
        ("https://youtu.be/c5ZgeZ0QdDI?t=2881", ("c5ZgeZ0QdDI", 2881)),
        ("https://youtu.be/c5ZgeZ0QdDI?si=abc&t=431", ("c5ZgeZ0QdDI", 431)),
        ("https://www.youtube.com/watch?v=c5ZgeZ0QdDI&t=1h2m3s", ("c5ZgeZ0QdDI", 3723)),
        ("https://www.youtube.com/live/c5ZgeZ0QdDI?t=90s", ("c5ZgeZ0QdDI", 90)),
        ("https://www.twitch.tv/videos/123?t=1h", None),
        ("javascript:alert(1)", None),
        ("https://youtu.be/<script>", None),
        (None, None),
    ],
)
def test_reads_video_links(link: str | None, expected: tuple[str, float] | None) -> None:
    assert parse_link(link) == expected


def test_pauses_push_the_rest_of_the_video_back() -> None:
    link = "https://youtu.be/c5ZgeZ0QdDI?t="
    vod = find_vod(f"{link}100", f"{link}600", None, [Pause(300, 60)])
    assert vod is not None
    assert vod.exact
    assert vod.second_of(400) - vod.second_of(299) == 101 + 60


def test_without_a_start_the_time_is_an_estimate() -> None:
    vod = find_vod(None, None, "https://youtu.be/c5ZgeZ0QdDI?t=100")
    assert vod is not None
    assert not vod.exact
    assert vod.start_second > 100
