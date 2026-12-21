"""Gets finished matches from Riot's official match service (match-v5)."""

import json
import os
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

TIMEOUT_SECONDS = 20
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


def load_key(file: Path) -> str | None:
    """From the RIOT_API_KEY variable, or from a text file that git ignores."""
    key = os.environ.get("RIOT_API_KEY") or (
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
        platform = match_id.split("_")[0]
        region = next((r for r, platforms in REGIONS.items() if platform in platforms), None)
        if region is None:
            raise RiotApiError(f"{platform} is not a public server, so Riot has no timeline for it")
        base = f"{self._address.format(region=region)}/lol/match/v5/matches/{match_id}"
        match, timeline = self._get(base), self._get(f"{base}/timeline")
        self._folder.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps({"match": match, "timeline": timeline}), encoding="utf-8")
        return match, timeline

    def _get(self, url: str) -> Json:
        request = urllib.request.Request(url, headers={"X-Riot-Token": self._key or ""})
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                return dict(json.load(response))
        except urllib.error.HTTPError as error:
            reason = PROBLEMS.get(error.code, f"Riot answered with error {error.code}")
            raise RiotApiError(reason) from error
        except urllib.error.URLError as error:
            raise RiotApiError("Riot's match service could not be reached") from error
