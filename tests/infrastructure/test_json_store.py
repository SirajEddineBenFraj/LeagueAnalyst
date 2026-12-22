from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pytest

from league_analyst.infrastructure.json_store import JsonStore


def test_a_file_can_be_read_while_it_is_saved_again(tmp_path: Path) -> None:
    """Windows refuses to open a file that is being replaced, and to replace one that is open."""
    store = JsonStore(list[int], tmp_path / "game.json")
    store.save([0])
    with ThreadPoolExecutor(1) as pool:
        saving = pool.submit(lambda: [store.save([number] * 2000) for number in range(150)])
        while not saving.done():
            assert store.load()
        saving.result()
    assert store.load() == [149] * 2000


def test_a_file_that_stays_closed_is_an_error(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def closed(path: Path) -> bytes:
        raise PermissionError(path)

    monkeypatch.setattr(Path, "read_bytes", closed)
    monkeypatch.setattr("league_analyst.infrastructure.json_store.SECONDS_TO_WAIT", 0.05)
    with pytest.raises(PermissionError):
        JsonStore(int, tmp_path / "game.json").load()
