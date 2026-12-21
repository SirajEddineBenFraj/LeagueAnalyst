import os
from pathlib import Path

from league_analyst.infrastructure.champions import ChampionCatalog
from league_analyst.infrastructure.replay_library import ReplayLibrary
from league_analyst.infrastructure.rofl import read_replay
from tests.riot_samples import CHAMPIONS, write_replay

CATALOG = ChampionCatalog({c: c for c in CHAMPIONS}, Path())


def save(folder: Path, number: int, me: str, friend: str = "stranger_") -> None:
    """A game where the first player is `me`, next to a friend and eight strangers."""
    path = write_replay(folder / f"EUW1-{number:010}.rofl")
    text = path.read_bytes().replace(b"account-0", me.encode().ljust(9, b"_"))
    text = text.replace(b"account-1", friend.encode())
    for stranger in range(2, 10):
        text = text.replace(b"account-%d" % stranger, b"s%02d-%05d" % (stranger, number))
    path.write_bytes(text)
    os.utime(path, (number, number))


def test_finds_both_accounts_of_the_same_person(tmp_path: Path) -> None:
    """The friend is in more games than either account, but always next to one of them."""
    for number in range(1, 12):
        friend = "friend___" if number > 3 else f"other-{number:03}"
        save(tmp_path, number, "main" if number < 7 else "second", friend)
    replays = ReplayLibrary([tmp_path], CATALOG).replays()
    assert [replay.path.stem for replay in replays[:2]] == ["EUW1-0000000011", "EUW1-0000000010"]
    assert [replay.me and replay.me.champion for replay in replays] == ["Gnar"] * 11


def test_a_few_replays_are_not_enough_to_know(tmp_path: Path) -> None:
    save(tmp_path, 1, "main")
    (tmp_path / "broken.rofl").write_bytes(b"nothing")
    (replay,) = ReplayLibrary([tmp_path], CATALOG).replays()
    assert replay.me is None
    assert replay.champions == CHAMPIONS
    assert read_replay(replay.path).match_id == "EUW1_0000000001"
