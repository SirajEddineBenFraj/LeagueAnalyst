from pathlib import Path

import pytest

from league_analyst.interface.cli import main
from tests.builders import simulated_season, write_oracles_elixir

BLUE = "T0:top-1,jungle-1,mid-1,bot-0,support-0"
RED = "T1:top-2,jungle-2,mid-2,bot-3,support-3"


@pytest.fixture(autouse=True)
def in_empty_folder(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_trains_and_compares_drafts(
    in_empty_folder: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (in_empty_folder / "data" / "raw").mkdir(parents=True)
    write_oracles_elixir(in_empty_folder / "data" / "raw" / "2026.csv", simulated_season(2000))
    assert main(["train"]) == 0
    assert ", better than always guessing" in capsys.readouterr().out
    assert main(["draft", "--blue", BLUE, "--red", RED]) == 0
    output = capsys.readouterr().out
    assert output.startswith("T0 win the draft")
    assert "bot-0 + support-0" in output


def test_explains_missing_data(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["train"]) == 1
    assert "Found 0 complete games" in capsys.readouterr().err


def test_rejects_an_incomplete_team() -> None:
    with pytest.raises(SystemExit):
        main(["draft", "--blue", "T0:Gnar", "--red", RED])
