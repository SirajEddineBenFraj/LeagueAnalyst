"""Plays a replay in League itself, at the right second and with the camera on one player.

League answers on this computer while a replay is open, if `EnableReplayApi=1` is in its game.cfg.
Only replays of the current patch can be played.
"""

import json
import os
import re
import ssl
import time
import urllib.request
from collections.abc import Callable
from http.client import HTTPException
from pathlib import Path
from typing import Any

ADDRESS = "https://127.0.0.1:2999/replay"
SETTINGS = Path(
    os.environ.get("PROGRAMDATA", ""),
    "Riot Games/Metadata/league_of_legends.live/league_of_legends.live.product_settings.yaml",
)
"""Where Riot's launcher writes down the League folder."""
SECONDS_TO_OPEN = 90
SECONDS_BETWEEN_TRIES = 1.5


class LeagueClientError(RuntimeError):
    pass


def _open_file(path: Path) -> None:
    if not hasattr(os, "startfile"):
        raise LeagueClientError("Replays can only be opened in League on Windows")
    try:
        os.startfile(path)
    except OSError as error:
        raise LeagueClientError(
            "Windows didn't let League open the replay. Start League from the Riot Client first, "
            "then press the button again"
        ) from error


def installed_patch(settings: Path = SETTINGS) -> str | None:
    """Like "16.24". None when League is not on this computer."""
    try:
        folder = re.search(r'product_install_full_path: "(.+)"', settings.read_text("utf-8"))
        if folder is None:
            return None
        metadata = Path(folder[1].replace("\\\\", "/"), "Game", "code-metadata.json")
        version = str(json.loads(metadata.read_text("utf-8"))["version"])
    except (OSError, ValueError, KeyError):
        return None
    return ".".join(version.split(".")[:2])


class ReplayPlayer:
    def __init__(
        self,
        address: str = ADDRESS,
        open_file: Callable[[Path], None] = _open_file,
        patience: float = 1.0,
    ) -> None:
        self._address = address
        self._open_file = open_file
        self._patience = patience

    def watch(self, replay: Path, second: float, player: str | None) -> None:
        """Opens the replay unless one is already playing, and then goes to that moment."""
        if self._ask("playback") is None:
            self._open_file(replay)
            self._wait()
        self._ask("playback", {"time": max(0.0, second), "paused": False})
        if player:
            camera = {"cameraAttached": True, "selectionName": player}
            self._ask("render", camera)

    def _wait(self) -> None:
        for _ in range(int(SECONDS_TO_OPEN / SECONDS_BETWEEN_TRIES)):
            time.sleep(SECONDS_BETWEEN_TRIES * self._patience)
            state = self._ask("playback")
            if state and state.get("length", 0) > 0:
                return
        raise LeagueClientError(
            "League didn't answer. To follow the replay it needs "
            "the line EnableReplayApi=1 under [General] in Config\\game.cfg in your League folder"
        )

    def _ask(self, what: str, change: dict[str, Any] | None = None) -> dict[str, Any] | None:
        """None while no replay is open."""
        request = urllib.request.Request(
            f"{self._address}/{what}",
            json.dumps(change).encode() if change else None,
            {"Content-Type": "application/json"},
        )
        # League signs this address itself. It never leaves this computer.
        trust = ssl._create_unverified_context() if self._address.startswith("https") else None
        try:
            with urllib.request.urlopen(request, timeout=3, context=trust) as response:
                return dict(json.loads(response.read() or b"{}"))
        except (OSError, HTTPException, ValueError):
            return None
