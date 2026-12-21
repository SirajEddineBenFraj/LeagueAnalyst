import json
from pathlib import Path

import pytest

from league_analyst.domain.draft import Role, Side
from league_analyst.infrastructure.item_catalog import load_items
from league_analyst.infrastructure.riot_lanes import LaneReader
from tests.infrastructure.test_pro_library import CATALOG, sample
from tests.riot_samples import riot_match, riot_timeline


@pytest.fixture
def lanes(tmp_path: Path) -> LaneReader:
    def item(cost: int, **more: object) -> dict[str, object]:
        gold = {"total": cost, "purchasable": True}
        return {"name": "Item", "gold": gold, "maps": {"11": True}, **more}

    items = {"1": item(300, into=["2"]), "2": item(3000), "3": item(1100, tags=["Boots"])}
    items["4"] = item(3000) | {"maps": {"11": False}}
    file = tmp_path / "item.json"
    file.write_text(json.dumps({"data": items}), encoding="utf-8")

    timeline = riot_timeline()
    frames = timeline["info"]["frames"]
    for frame in frames:
        for number, state in frame["participantFrames"].items():
            state |= {"xp": 0, "championStats": {"health": 50, "healthMax": 100}}
            if number == "2" and frame["timestamp"]:
                state |= {"position": {"x": 3821, "y": 7901}, "jungleMinionsKilled": 24}

    def event(kind: str, second: int, **more: object) -> None:
        entry = {"type": kind, "timestamp": second * 1000, **more}
        frames[-(-second // 60)]["events"].append(entry)

    for number, second in ((1, 90), (6, 95)):
        event("LEVEL_UP", second, participantId=number, level=2)
    for bought, second in ((1, 5), (1, 200), (3, 400), (2, 700)):
        event("ITEM_PURCHASED", second, participantId=1, itemId=bought)
    place = {"x": 1000, "y": 9000}
    event("CHAMPION_KILL", 190, killerId=2, victimId=6, assistingParticipantIds=[1], position=place)
    event("CHAMPION_KILL", 300, killerId=6, victimId=1, position=place)
    for second in (400, 405, 410):
        event("ELITE_MONSTER_KILL", second, killerId=2, monsterType="HORDE", position=place)
    return LaneReader(sample(1), riot_match(), timeline, CATALOG.display_name, load_items(file))


def test_reads_one_lane(lanes: LaneReader) -> None:
    lane = lanes.lane(Side.BLUE, Role.TOP)
    assert (lane.me.champion, lane.them.champion) == ("Gnar", "Jax")
    assert (lane.me.levels[2], lane.them.levels[2]) == (90, 95)
    assert lane.me.first_reset == 200
    assert [buy.clock for buy in lane.me.items] == [700]
    assert [(kill.clock, kill.mine, kill.alone) for kill in lane.kills] == [
        (190, True, False),
        (300, False, True),
    ]
    assert lane.kills[0].killers == ("Vi", "Gnar")
    assert (lane.kills[0].my_level, len(lane.minutes)) == (2, 16)


def test_reads_the_clear_and_why_the_gank_worked(lanes: LaneReader) -> None:
    game = lanes.jungle(Side.BLUE)
    assert {step.place for step in game.clear} == {"blue side Blue buff"}
    assert game.camps_cleared == 6
    gank = game.first_gank
    assert gank is not None
    assert (gank.clock, gank.what, gank.place) == (190, "Killed Jax with Gnar", "top lane")
    assert "Jax was past the middle of the lane, far from a tower" in gank.reasons
    assert "Jax was already down to 50% health" in gank.reasons


def test_counts_grubs_taken_together_once(lanes: LaneReader) -> None:
    (grubs,) = [move for move in lanes.jungle(Side.BLUE).moves if "grub" in move.what]
    assert grubs.what == "Took 3 grubs"
    # The enemy jungler stands in the red base, which is on neither half's far side from here.
    assert not any("Sejuani was away, on the top" in reason for reason in grubs.reasons)


def test_reads_the_other_jungler_too(lanes: LaneReader) -> None:
    deaths = [move for move in lanes.jungle(Side.RED).moves if not move.success]
    assert deaths == []
