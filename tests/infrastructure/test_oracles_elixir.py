from pathlib import Path

import pytest

from league_analyst.domain.draft import Role
from league_analyst.domain.players import Stat
from league_analyst.infrastructure.oracles_elixir import OraclesElixirHistory
from tests.builders import simulated_season, write_oracles_elixir


def test_reads_back_every_game(tmp_path: Path) -> None:
    season = simulated_season(30)
    write_oracles_elixir(tmp_path / "2026.csv", season)
    found = list(OraclesElixirHistory([tmp_path / "2026.csv"]).matches())
    assert [game.draft for game in found] == [game.draft for game in season]
    assert [game.blue_won for game in found] == [game.blue_won for game in season]
    assert [game.moves for game in found] == [game.moves for game in season]
    assert [game.first_pick for game in found] == [game.first_pick for game in season]
    assert found[0].checkpoints[0].gold_lead == pytest.approx(season[0].checkpoints[0].gold_lead)


def test_skips_incomplete_games(tmp_path: Path, caplog: pytest.LogCaptureFixture) -> None:
    file = tmp_path / "2026.csv"
    write_oracles_elixir(file, simulated_season(3))
    lines = file.read_text(encoding="utf-8").splitlines()
    file.write_text("\n".join(lines[:1] + lines[2:]), encoding="utf-8")
    assert len(list(OraclesElixirHistory([file]).matches())) == 2
    assert "Skipped 1 incomplete games" in caplog.text


def test_games_without_timeline_numbers_still_count(tmp_path: Path) -> None:
    file = tmp_path / "2026.csv"
    write_oracles_elixir(file, simulated_season(2))
    lines = [line.split(",")[:8] for line in file.read_text(encoding="utf-8").splitlines()]
    file.write_text("\n".join(",".join(line) for line in lines), encoding="utf-8")
    assert [game.checkpoints for game in OraclesElixirHistory([file]).matches()] == [(), ()]


def test_rejects_a_page_saved_as_csv(tmp_path: Path) -> None:
    file = tmp_path / "2026.csv"
    file.write_text("<html>Quota exceeded</html>", encoding="utf-8")
    with pytest.raises(ValueError, match="not an Oracle's Elixir file"):
        list(OraclesElixirHistory([file]).matches())


def test_measures_what_professionals_reach(tmp_path: Path) -> None:
    write_oracles_elixir(tmp_path / "2026.csv", simulated_season(5))
    levels = OraclesElixirHistory([tmp_path / "2026.csv"]).benchmarks().quantiles
    assert levels[Role.MID][Stat.CS][10] == 8
    assert Stat.CS not in levels[Role.SUPPORT]
