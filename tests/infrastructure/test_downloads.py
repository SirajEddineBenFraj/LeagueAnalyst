from collections.abc import Iterator
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Thread

import pytest

from league_analyst.infrastructure.downloads import (
    DownloadError,
    RefusedError,
    download,
    download_champion_icons,
    find_match_file,
)

CONTENT = b"gameid,date\n"
LISTING = """
<div class="flip-entry" id="entry-abc-1"><div class="flip-entry-title">2025_LoL.csv</div></div>
<div class="flip-entry" id="entry-def_2"><div class="flip-entry-title">2026_LoL.csv</div></div>
"""
PAGES = {
    "/api/versions.json": b'["16.24.1", "16.23.1"]',
    "/cdn/16.24.1/data/en_US/champion.json": b'{"data": {"Gnar": {}, "MonkeyKing": {}}}',
}


class Handler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(429 if self.path == "/busy" else 200)
        if self.path == "/broken":
            self.send_header("Content-Length", "999")
        self.send_header("Content-Type", "text/html" if self.path == "/page" else "text/csv")
        self.end_headers()
        self.wfile.write(PAGES.get(self.path, CONTENT))

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def server() -> Iterator[str]:
    with HTTPServer(("127.0.0.1", 0), Handler) as http:
        Thread(target=http.serve_forever, args=(0.01,), daemon=True).start()
        yield f"http://127.0.0.1:{http.server_port}"
        http.shutdown()


def test_saves_a_file_with_the_right_fingerprint(server: str, tmp_path: Path) -> None:
    download(f"{server}/data", tmp_path / "new" / "2026.csv", sha256(CONTENT).hexdigest())
    assert (tmp_path / "new" / "2026.csv").read_bytes() == CONTENT


@pytest.mark.parametrize(
    ("path", "fingerprint", "message"),
    [
        ("/page", None, "web page"),
        ("/data", "0" * 64, "not the expected file"),
        ("/broken", None, "connection broke"),
    ],
)
def test_leaves_nothing_behind_when_the_file_is_wrong(
    server: str, tmp_path: Path, path: str, fingerprint: str | None, message: str
) -> None:
    with pytest.raises(DownloadError, match=message):
        download(server + path, tmp_path / "2026.csv", fingerprint)
    assert list(tmp_path.iterdir()) == []


def test_tells_a_refusal_from_a_broken_connection(server: str, tmp_path: Path) -> None:
    for path in ("/page", "/busy"):
        with pytest.raises(RefusedError):
            download(server + path, tmp_path / "2026.csv")
    with pytest.raises(DownloadError) as broken:
        download(f"{server}/broken", tmp_path / "2026.csv")
    assert not isinstance(broken.value, RefusedError)


def test_finds_the_file_of_a_year() -> None:
    assert find_match_file(LISTING, 2026) == "def_2"
    with pytest.raises(DownloadError, match="no match data for 2030"):
        find_match_file(LISTING, 2030)


def test_says_when_a_site_cannot_be_reached(tmp_path: Path) -> None:
    with pytest.raises(DownloadError, match="Could not reach"):
        download("http://127.0.0.1:9/data", tmp_path / "2026.csv")


def test_downloads_an_icon_for_every_champion(server: str, tmp_path: Path) -> None:
    assert download_champion_icons(tmp_path, server) == 2
    assert {file.name for file in tmp_path.iterdir()} == {
        "champion.json",
        "item.json",
        "Gnar.png",
        "MonkeyKing.png",
    }
