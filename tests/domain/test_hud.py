import pytest

from league_analyst.domain.hud import parse_clock_and_kills, parse_gold_and_towers


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("64.0K7", (64000, 7)),
        ("7.6K 0", (7600, 0)),
        ("7.6KO", (7600, 0)),
        ("101.3K11", (101300, 11)),
        ("64.0K", None),
        ("640K7", None),
        ("", None),
    ],
)
def test_gold_and_towers(text: str, expected: tuple[int, int] | None) -> None:
    assert parse_gold_and_towers(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("33:1213", (1992, 13)),
        ("04:02 0", (242, 0)),
        ("04:02O", (242, 0)),
        ("33:7213", None),
        ("REPLAY", None),
    ],
)
def test_clock_and_kills(text: str, expected: tuple[int, int] | None) -> None:
    assert parse_clock_and_kills(text) == expected
