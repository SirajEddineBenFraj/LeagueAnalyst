from league_analyst.domain.draft import Side
from league_analyst.domain.minimap import MinimapTracker, Sighting, describe_place

SIDES = {"Gnar": Side.RED, "Vayne": Side.BLUE}


def test_remembers_a_champion_for_a_few_seconds_only() -> None:
    tracker = MinimapTracker([Sighting(10, "Gnar", 0.1, 0.1)], SIDES, max_age=8)
    assert tracker.at(9) == ()
    assert [p.champion for p in tracker.at(18)] == ["Gnar"]
    assert tracker.at(19) == ()


def test_uses_the_latest_sighting_and_ignores_champions_not_in_the_game() -> None:
    sightings = [
        Sighting(12, "Gnar", 0.5, 0.5),
        Sighting(10, "Gnar", 0.1, 0.1),
        Sighting(12, "Senna", 0.9, 0.2),
    ]
    (position,) = MinimapTracker(sightings, SIDES).at(13)
    assert (position.champion, position.side, position.x) == ("Gnar", Side.RED, 0.5)


def test_names_places() -> None:
    assert describe_place(0.34, 0.30) == "Baron pit"
    assert describe_place(0.05, 0.95) == "blue base"
