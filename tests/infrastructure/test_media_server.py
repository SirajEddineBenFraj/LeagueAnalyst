import urllib.error
import urllib.request
from collections.abc import Iterator
from pathlib import Path

import pytest

from league_analyst.infrastructure.media_server import MediaServer


@pytest.fixture
def server() -> Iterator[MediaServer]:
    server = MediaServer()
    yield server
    server.stop()


def test_sends_only_the_requested_piece(server: MediaServer, tmp_path: Path) -> None:
    (tmp_path / "game.mp4").write_bytes(b"0123456789")
    request = urllib.request.Request(
        server.link(tmp_path / "game.mp4"), headers={"Range": "bytes=2-4"}
    )
    with urllib.request.urlopen(request) as response:
        assert response.status == 206
        assert response.read() == b"234"
        assert response.headers["Content-Type"] == "video/mp4"


def test_hides_every_other_file(server: MediaServer, tmp_path: Path) -> None:
    link = server.link(tmp_path / "game.mp4")
    for address in (link, link.rsplit("/", 1)[0] + "/pyproject.toml"):
        with pytest.raises(urllib.error.HTTPError, match="404"):
            urllib.request.urlopen(address)
