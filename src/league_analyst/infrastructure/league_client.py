"""Plays a replay in League itself, at the right second and with the camera on one player.

League answers on this computer while a replay is open, if `EnableReplayApi=1` is in its game.cfg.
Only replays of the current patch can be played.
"""

import json
import os
import ssl
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

ADDRESS = "https://127.0.0.1:2999/replay"
SECONDS_TO_OPEN = 90
SECONDS_BETWEEN_TRIES = 1.5


class LeagueClientError(RuntimeError):
    pass


def _open_file(path: Path) -> None:
    if not hasattr(os, "startfile"):
        raise LeagueClientError("Replays can only be opened in League on Windows")
    os.startfile(path)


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
            "League didn't answer. It only plays replays of the current patch, and it needs "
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
        except (urllib.error.URLError, TimeoutError, ValueError):
            return None
