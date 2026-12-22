"""Runs the real app on an invented season, for the tests in `app.test.mjs`.

python -m tests.browser.serve PORT [--empty]
"""

import json
import sys
import urllib.request
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import NoReturn
from urllib.error import URLError

import cv2
import numpy as np
import uvicorn

from league_analyst.domain.draft import Role
from league_analyst.interface.updates import learn
from league_analyst.interface.web import App
from league_analyst.interface.workspace import Workspace
from tests.builders import simulated_season, write_oracles_elixir


def offline(*_: object, **__: object) -> NoReturn:
    """Every page has to cope without the Internet, and a test may never depend on it."""
    raise URLError("there is no Internet in the tests")


def fill(workspace: Workspace) -> None:
    names = [f"{role}-{number}" for role in Role for number in range(8)]
    workspace.champions.mkdir(parents=True)
    listing = {"version": "16.24.1", "data": {name: {"name": name} for name in names}}
    (workspace.champions / "champion.json").write_text(json.dumps(listing), encoding="utf-8")
    (workspace.champions / "item.json").write_text('{"data": {}}', encoding="utf-8")
    _, icon = cv2.imencode(".png", np.full((8, 8, 3), 90, np.uint8))
    for name in names:
        (workspace.champions / f"{name}.png").write_bytes(icon.tobytes())
    workspace.match_data.mkdir(parents=True)
    write_oracles_elixir(workspace.match_data / "2026.csv", simulated_season(600))
    for _step in learn(workspace):
        pass


if __name__ == "__main__":
    urllib.request.urlopen = offline
    with TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        workspace = Workspace(Path(folder))
        if "--empty" not in sys.argv:
            fill(workspace)
        app = App(workspace, ()).build()
        uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]), log_level="error")
