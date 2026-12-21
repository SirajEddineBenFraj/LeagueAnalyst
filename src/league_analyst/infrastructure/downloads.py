"""Fetches the public files the project needs. Nothing here runs unless you ask for it."""

import hashlib
import re
import shutil
import urllib.request
from pathlib import Path
from urllib.parse import urlencode

ORACLES_ELIXIR_FOLDER = "1gLSw0RLjBbtaNy0dgnGQDAZOHIgCe-HH"
ORACLES_ELIXIR_PAGE = f"https://drive.google.com/drive/folders/{ORACLES_ELIXIR_FOLDER}"
TIMEOUT_SECONDS = 60


class DownloadError(RuntimeError):
    pass


def download(url: str, target: Path, sha256: str | None = None) -> None:
    """Writes the file only once it is complete and, if a fingerprint is given, genuine."""
    target.parent.mkdir(parents=True, exist_ok=True)
    unfinished = target.with_name(target.name + ".part")
    with urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS) as response:
        if response.headers.get_content_type() == "text/html":
            raise DownloadError(f"{url} answered with a web page instead of {target.name}")
        with unfinished.open("wb") as file:
            shutil.copyfileobj(response, file)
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
    with urllib.request.urlopen(listing_url, timeout=TIMEOUT_SECONDS) as response:
        file_id = find_match_file(response.read().decode("utf-8"), year)
    query = urlencode({"id": file_id, "export": "download", "confirm": "t"})
    target = folder / f"{year}.csv"
    try:
        download(f"https://drive.usercontent.google.com/download?{query}", target)
    except DownloadError as error:
        raise DownloadError(
            f"Google Drive refused the {year} match data, usually because too many people "
            f"downloaded it today. Try again later, or download it in your browser from "
            f"{ORACLES_ELIXIR_PAGE} and save it as {target}"
        ) from error
    return target


def find_match_file(listing: str, year: int) -> str:
    entries = re.findall(r'id="entry-([\w-]+)".*?flip-entry-title">([^<]+)<', listing, re.DOTALL)
    for file_id, name in entries:
        if name.startswith(f"{year}_"):
            return str(file_id)
    raise DownloadError(f"Oracle's Elixir has no match data for {year}")
