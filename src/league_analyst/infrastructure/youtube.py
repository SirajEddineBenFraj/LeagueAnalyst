"""Finds videos that follow one player, through YouTube's official data service.

Searching needs a free key from Google. Without one, people can still pin videos by their link.
"""

import json
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from http.client import HTTPException
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from league_analyst.domain.draft import Role
from league_analyst.domain.vod import parse_link
from league_analyst.infrastructure.json_store import JsonStore

SEARCH = "https://www.googleapis.com/youtube/v3/search"
TITLES = "https://www.youtube.com/oembed"
PAGE = "https://www.youtube.com/results"
TIMEOUT_SECONDS = 15
KEEP_SECONDS = 7 * 24 * 3600
"""A free key allows about a hundred searches a day."""

type Json = dict[str, Any]


class YouTubeError(RuntimeError):
    pass


@dataclass(frozen=True)
class Subject:
    """A lane matchup, or one champion's clear when there is no opponent."""

    role: Role
    me: str
    them: str | None = None

    @property
    def words(self) -> str:
        """The way channels with player-view videos name them."""
        if self.them:
            return f"{self.me} {self.role} vs {self.them} challenger replay"
        return f"{self.me} jungle full clear guide challenger"


@dataclass(frozen=True)
class PlayerVideo:
    video_id: str
    title: str
    channel: str = ""
    published: str = ""
    start_second: float = 0
    """When the game clock reads 0:00."""


@dataclass(frozen=True)
class Pins:
    videos: dict[str, tuple[PlayerVideo, ...]] = field(default_factory=dict)


class YouTube:
    def __init__(
        self, key: str | None, folder: Path, search: str = SEARCH, titles: str = TITLES
    ) -> None:
        self._key = key
        self._folder = folder
        self._search = search
        self._titles = titles
        self._pins = JsonStore(Pins, folder / "pinned.json")

    @property
    def has_key(self) -> bool:
        return self._key is not None

    @staticmethod
    def page(subject: Subject) -> str:
        return f"{PAGE}?{urlencode({'search_query': subject.words})}"

    def find(self, subject: Subject) -> list[PlayerVideo]:
        if not self._key:
            return []
        file = self._folder / f"{_name(subject)}.json"
        if file.is_file() and time.time() - file.stat().st_mtime < KEEP_SECONDS:
            answer = json.loads(file.read_text(encoding="utf-8"))
        else:
            question = {
                "part": "snippet",
                "type": "video",
                "videoEmbeddable": "true",
                "maxResults": 25,
                "q": subject.words,
            }
            answer = self._get(
                f"{self._search}?{urlencode(question)}", {"X-goog-api-key": self._key}
            )
            self._folder.mkdir(parents=True, exist_ok=True)
            file.write_text(json.dumps(answer), encoding="utf-8")
        videos = [
            PlayerVideo(
                entry["id"]["videoId"],
                entry["snippet"]["title"].replace("&#39;", "'").replace("&amp;", "&"),
                entry["snippet"]["channelTitle"],
                entry["snippet"]["publishedAt"][:10],
            )
            for entry in answer.get("items", [])
        ]
        return [video for video in videos if _shows(video.title, subject)]

    def pinned(self, subject: Subject) -> tuple[PlayerVideo, ...]:
        return self._load().videos.get(_name(subject), ())

    def pin(self, subject: Subject, link: str, start_second: float | None = None) -> PlayerVideo:
        """Pinning a video again changes where its game starts."""
        found = parse_link(link)
        if not found:
            raise ValueError("Paste a link to a YouTube video")
        video_id, linked_second = found
        address = f"https://www.youtube.com/watch?v={video_id}"
        about = self._get(f"{self._titles}?{urlencode({'url': address, 'format': 'json'})}")
        start = linked_second if start_second is None else start_second
        video = PlayerVideo(video_id, about["title"], about["author_name"], "", max(0.0, start))
        others = [pinned for pinned in self.pinned(subject) if pinned.video_id != video_id]
        self._save(subject, (video, *others))
        return video

    def unpin(self, subject: Subject, video_id: str) -> None:
        self._save(subject, tuple(v for v in self.pinned(subject) if v.video_id != video_id))

    def _load(self) -> Pins:
        try:
            return self._pins.load()
        except FileNotFoundError:
            return Pins()

    def _save(self, subject: Subject, videos: tuple[PlayerVideo, ...]) -> None:
        self._pins.save(Pins({**self._load().videos, _name(subject): videos}))

    def _get(self, url: str, headers: dict[str, str] | None = None) -> Json:
        request = urllib.request.Request(url, headers=headers or {})
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                return dict(json.load(response))
        except urllib.error.HTTPError as error:
            problems = {
                400: "YouTube didn't accept the key, or the link is wrong",
                401: "The owner of this video doesn't allow it to play in other apps",
                403: "The YouTube key has no searches left today, or is not switched on",
                404: "YouTube has no video under this link",
            }
            problem = problems.get(error.code, f"YouTube answered with error {error.code}")
            raise YouTubeError(problem) from error
        except (OSError, HTTPException) as error:
            raise YouTubeError("YouTube could not be reached") from error


def _shows(title: str, subject: Subject) -> bool:
    """Whether the video follows my champion, which the titles name first."""
    folded = title.casefold()
    me = folded.find(subject.me.casefold())
    if not subject.them:
        return me >= 0
    return 0 <= me < folded.find(subject.them.casefold())


def _name(subject: Subject) -> str:
    text = f"{subject.role}-{subject.me}-{subject.them or 'clear'}"
    return "".join(letter for letter in text if letter.isalnum() or letter == "-").lower()
