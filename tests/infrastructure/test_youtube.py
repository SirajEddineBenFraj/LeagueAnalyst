import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from league_analyst.domain.draft import Role
from league_analyst.infrastructure.youtube import Subject, YouTube, YouTubeError

LANE = Subject(Role.TOP, "K'Sante", "Rumble")
TITLES = [
    "K&#39;Sante Top vs Rumble - KR Challenger Patch 26.04",
    "RUMBLE vs K&#39;SANTE (TOP)",
    "Something else",
]
VIDEO = "c5ZgeZ0QdDI"
asked: list[tuple[str, str | None]] = []


class Google(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        asked.append((self.path, self.headers.get("X-goog-api-key")))
        snippet = {"channelTitle": "Replays", "publishedAt": "2026-02-01T00:00:00Z"}
        items = [{"id": {"videoId": VIDEO}, "snippet": {**snippet, "title": t}} for t in TITLES]
        about = {"title": "A lane", "author_name": "Someone"}
        missing = "missing0000" in self.path
        self.send_response(404 if missing else 200)
        self.end_headers()
        content = about if self.path.startswith("/titles") else {"items": items}
        self.wfile.write(json.dumps(content).encode())

    def log_message(self, format: str, *args: object) -> None:
        pass


@pytest.fixture
def google() -> Iterator[str]:
    asked.clear()
    with HTTPServer(("127.0.0.1", 0), Google) as http:
        threading.Thread(target=http.serve_forever, args=(0.01,), daemon=True).start()
        yield f"http://127.0.0.1:{http.server_port}"
        http.shutdown()


def test_finds_videos_that_follow_my_champion(google: str, tmp_path: Path) -> None:
    youtube = YouTube("secret", tmp_path, f"{google}/search", f"{google}/titles")
    (video,) = youtube.find(LANE)
    assert video.title == "K'Sante Top vs Rumble - KR Challenger Patch 26.04"
    assert youtube.find(LANE) == [video]
    ((path, key),) = asked
    assert key == "secret"
    assert "secret" not in path


def test_without_a_key_there_is_a_page_to_open(tmp_path: Path) -> None:
    youtube = YouTube(None, tmp_path)
    assert youtube.find(LANE) == []
    assert "Rumble+challenger+replay" in youtube.page(LANE)
    assert "full+clear" in youtube.page(Subject(Role.JUNGLE, "Lee Sin"))


def test_pins_a_video_and_remembers_where_its_game_starts(google: str, tmp_path: Path) -> None:
    youtube = YouTube(None, tmp_path, f"{google}/search", f"{google}/titles")
    link = f"https://youtu.be/{VIDEO}?t=30"
    assert youtube.pin(LANE, link).start_second == 30
    youtube.pin(LANE, link, 42)
    (video,) = youtube.pinned(LANE)
    assert (video.title, video.start_second) == ("A lane", 42)
    assert youtube.pinned(Subject(Role.TOP, "Rumble", "K'Sante")) == ()
    youtube.unpin(LANE, VIDEO)
    assert youtube.pinned(LANE) == ()


def test_explains_links_that_do_not_work(google: str, tmp_path: Path) -> None:
    youtube = YouTube(None, tmp_path, titles=f"{google}/titles")
    with pytest.raises(ValueError, match="Paste a link"):
        youtube.pin(LANE, "https://example.com/video")
    with pytest.raises(YouTubeError, match="no video"):
        youtube.pin(LANE, "https://youtu.be/missing0000")
