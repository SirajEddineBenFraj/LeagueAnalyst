"""Fetches the public files the project needs. Nothing here runs unless you ask for it."""

import hashlib
import json
import re
import shutil
import urllib.request
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from http.client import HTTPResponse
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode, urlsplit

ORACLES_ELIXIR_FOLDER = "1gLSw0RLjBbtaNy0dgnGQDAZOHIgCe-HH"
DATA_DRAGON = "https://ddragon.leagueoflegends.com"
# Pinned to one version and checked by fingerprint, because model files can contain code.
MINIMAP_DETECTOR = (
    "https://huggingface.co/boboyes/leagueoflegends-minimap-detection/resolve/"
    "5c98bdcfa1961a3bb1be57591e7d20d6eb0ac531/yolo11s-minimap.pt"
)
MINIMAP_DETECTOR_SHA256 = "a279e0986b34a453e84974af30d6d954e92ecd3236025073278357c75aef5993"
TIMEOUT_SECONDS = 60


class DownloadError(RuntimeError):
    pass


class NotPublishedError(DownloadError):
    pass


class RefusedError(DownloadError):
    """The site answered, but not with the file."""


@contextmanager
def _open(url: str) -> Iterator[HTTPResponse]:
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS) as response:
            yield response
    except HTTPError as error:
        raise RefusedError(f"{urlsplit(url).netloc} refused: {error.reason}") from error
    except (URLError, ConnectionError, TimeoutError) as error:
        reason = getattr(error, "reason", error)
        raise DownloadError(f"Could not reach {urlsplit(url).netloc}: {reason}") from error


def download(url: str, target: Path, sha256: str | None = None) -> None:
    """Writes the file only once it is complete and, if a fingerprint is given, genuine."""
    target.parent.mkdir(parents=True, exist_ok=True)
    unfinished = target.with_name(target.name + ".part")
    with _open(url) as response:
        if response.headers.get_content_type() == "text/html":
            raise RefusedError(f"{url} answered with a web page instead of {target.name}")
        with unfinished.open("wb") as file:
            shutil.copyfileobj(response, file)
        size = response.headers["Content-Length"]
    if size and unfinished.stat().st_size != int(size):
        unfinished.unlink()
        raise DownloadError(f"The connection broke while downloading {target.name}. Try again")
    if sha256:
        with unfinished.open("rb") as file:
            found = hashlib.file_digest(file, "sha256").hexdigest()
        if found != sha256:
            unfinished.unlink()
            raise DownloadError(f"{target.name} is not the expected file (fingerprint {found})")
    unfinished.replace(target)


def download_match_data(year: int, folder: Path) -> Path:
    """Oracle's Elixir publishes one file per year in a public Google Drive folder."""
    listing_url = f"https://drive.google.com/embeddedfolderview?id={ORACLES_ELIXIR_FOLDER}"
    with _open(listing_url) as response:
        file_id = find_match_file(response.read().decode("utf-8"), year)
    query = urlencode({"id": file_id, "export": "download", "confirm": "t"})
    target = folder / f"{year}.csv"
    try:
        download(f"https://drive.usercontent.google.com/download?{query}", target)
    except RefusedError as error:
        raise RefusedError(
            f"Google refused the match file of {year}, usually because too many people downloaded "
            f"it. Your browser is usually still allowed when you are signed in to Google: on the "
            f"Data page, open the folder, save the file that begins with {year}, and add it"
        ) from error
    return target


def find_match_file(listing: str, year: int) -> str:
    entries = re.findall(r'id="entry-([\w-]+)".*?flip-entry-title">([^<]+)<', listing, re.DOTALL)
    for file_id, name in entries:
        if name.startswith(f"{year}_"):
            return str(file_id)
    raise NotPublishedError(f"Oracle's Elixir has no match data for {year}")


def latest_patch(source: str = DATA_DRAGON) -> str:
    with _open(f"{source}/api/versions.json") as reply:
        return str(json.load(reply)[0])


def download_champion_icons(folder: Path, source: str = DATA_DRAGON) -> int:
    """Riot's official icons, names and items, for the current patch."""
    version = latest_patch(source)
    data = f"{source}/cdn/{version}/data/en_US"
    with _open(f"{data}/champion.json") as reply:
        champions = json.load(reply)["data"]
    with ThreadPoolExecutor(max_workers=8) as pool:
        jobs = [
            pool.submit(
                download,
                f"{source}/cdn/{version}/img/champion/{key}.png",
                folder / f"{key}.png",
            )
            for key in champions
        ]
        for job in jobs:
            job.result()
    download(f"{data}/item.json", folder / "item.json")
    # The last one, because it says which patch the folder is from.
    download(f"{data}/champion.json", folder / "champion.json")
    return len(jobs)


def download_minimap_detector(target: Path) -> None:
    """A YOLO model by boboyes, licensed CC BY-NC 4.0: free for non-commercial use, with credit."""
    download(MINIMAP_DETECTOR, target, MINIMAP_DETECTOR_SHA256)
