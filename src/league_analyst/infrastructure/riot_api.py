"""Gets finished matches from Riot's official match service (match-v5)."""

import json
import os
import time
import urllib.error
import urllib.request
from http.client import HTTPException
from pathlib import Path
from typing import Any
from urllib.parse import quote

TIMEOUT_SECONDS = 20
TRIES_WHEN_BUSY = 3
SOLO_QUEUE = 420
REGIONS = {
    "americas": ("NA1", "BR1", "LA1", "LA2"),
    "asia": ("KR", "JP1"),
    "europe": ("EUW1", "EUN1", "ME1", "TR1", "RU"),
    "sea": ("OC1", "SG2", "TW2", "VN2", "PH2", "TH2"),
}
PROBLEMS = {
    401: "Riot didn't accept the key",
    403: "The Riot key has expired or is wrong. Development keys last 24 hours",
    404: "Riot no longer has this match. Timelines are kept for about a year",
    429: "Too many requests to Riot. Wait two minutes and try again",
}

type Json = dict[str, Any]


class RiotApiError(RuntimeError):
    pass


class _BusyError(Exception):
    """A key allows a number of questions per two minutes. Riot says how long to wait."""

    def __init__(self, seconds: float) -> None:
        self.seconds = min(seconds, 120)


def load_key(file: Path, variable: str = "RIOT_API_KEY") -> str | None:
    """From an environment variable, or from a text file that git ignores."""
    key = os.environ.get(variable) or (
        file.read_text(encoding="utf-8-sig") if file.is_file() else ""
    )
    return key.strip() or None


class RiotMatches:
    """Keeps every match it fetched, so each one is only asked for once."""

    def __init__(self, key: str | None, folder: Path, address: str | None = None) -> None:
        self._key = key
        self._folder = folder
        self._address = address or "https://{region}.api.riotgames.com"

    def fetch(self, match_id: str) -> tuple[Json, Json] | None:
        """The match and its timeline, or None if there is no key and no saved copy."""
        file = self._folder / f"{match_id}.json"
        if file.is_file():
            saved = json.loads(file.read_text(encoding="utf-8"))
            return saved["match"], saved["timeline"]
        if not self._key:
            return None
        base = f"{self._server(match_id.split('_')[0])}/lol/match/v5/matches/{match_id}"
        match, timeline = self._get(base), self._get(f"{base}/timeline")
        self._folder.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps({"match": match, "timeline": timeline}), encoding="utf-8")
        return match, timeline

    @property
    def has_key(self) -> bool:
        return self._key is not None

    def recent(self, name: str, tag: str, platform: str, count: int) -> list[str]:
        """A player's latest ranked games."""
        server = self._server(platform)
        who = f"{quote(name, safe='')}/{quote(tag, safe='')}"
        account = self._get(f"{server}/riot/account/v1/accounts/by-riot-id/{who}")
        games = f"{server}/lol/match/v5/matches/by-puuid/{account['puuid']}/ids"
        return list(self._get(f"{games}?queue={SOLO_QUEUE}&count={count}"))

    def summary(self, match_id: str) -> Json:
        """The match without its timeline, which is ten times smaller."""
        file = self._folder / f"{match_id}.summary.json"
        if file.is_file():
            return dict(json.loads(file.read_text(encoding="utf-8")))
        server = self._server(match_id.split("_")[0])
        match = dict(self._get(f"{server}/lol/match/v5/matches/{match_id}"))
        self._folder.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(match), encoding="utf-8")
        return match

    def _server(self, platform: str) -> str:
        region = next((r for r, platforms in REGIONS.items() if platform in platforms), None)
        if region is None:
            raise RiotApiError(f"{platform} is not a public server, so Riot has no timeline for it")
        return self._address.format(region=region)

    def _get(self, url: str) -> Any:
        for _ in range(TRIES_WHEN_BUSY):
            try:
                return self._get_once(url)
            except _BusyError as busy:
                time.sleep(busy.seconds)
        raise RiotApiError(PROBLEMS[429])

    def _get_once(self, url: str) -> Any:
        request = urllib.request.Request(url, headers={"X-Riot-Token": self._key or ""})
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code == 429:
                raise _BusyError(float(error.headers.get("Retry-After") or 10)) from error
            reason = PROBLEMS.get(error.code, f"Riot answered with error {error.code}")
            raise RiotApiError(reason) from error
        except (OSError, HTTPException) as error:
            raise RiotApiError("Riot's match service could not be reached") from error
