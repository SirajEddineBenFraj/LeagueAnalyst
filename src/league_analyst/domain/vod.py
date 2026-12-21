"""Where to find a game in a broadcast."""

import re
from collections.abc import Sequence
from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse

LONGEST_DRAFT_SECONDS = 540
"""How long a tournament draft and its loading screen usually take."""
# People link to the moment the broadcast cuts to the game, a little after its clock starts. In
# three 2026 finals that was 12, 23 and 23 seconds in.
START_LINK_DELAY = 19


@dataclass(frozen=True)
class Pause:
    clock: float
    seconds: float


@dataclass(frozen=True)
class Vod:
    video_id: str
    """On YouTube."""
    draft_second: float | None
    start_second: float
    """When the game clock reads 0:00."""
    exact: bool
    """True means within about ten seconds. False means only the draft's start is known."""
    pauses: tuple[Pause, ...] = ()

    def second_of(self, clock: float) -> float:
        """Broadcasts keep running through pauses, so every pause pushes the rest back."""
        return self.start_second + clock + sum(p.seconds for p in self.pauses if p.clock < clock)


def find_vod(
    draft: str | None, start: str | None, any_link: str | None, pauses: Sequence[Pause] = ()
) -> Vod | None:
    """Takes the links a wiki has for a game: to its draft, to its start, or just to the game."""
    draft_at, start_at = parse_link(draft or any_link), parse_link(start)
    if start_at:
        same = draft_at and draft_at[0] == start_at[0]
        first = draft_at[1] if draft_at and same else None
        begins = start_at[1] - START_LINK_DELAY
        return Vod(start_at[0], first, begins, exact=True, pauses=tuple(pauses))
    if draft_at:
        begins = draft_at[1] + LONGEST_DRAFT_SECONDS
        return Vod(draft_at[0], draft_at[1], begins, exact=False, pauses=tuple(pauses))
    return None


def parse_link(link: str | None) -> tuple[str, float] | None:
    """The video and second of a YouTube link. None for anything else."""
    if not link:
        return None
    url = urlparse(link.strip())
    query = parse_qs(url.query)
    host = (url.hostname or "").removeprefix("www.").removeprefix("m.")
    if host == "youtu.be":
        video = url.path.strip("/")
    elif host == "youtube.com":
        video = query.get("v", [url.path.rpartition("/")[2]])[0]
    else:
        return None
    if not re.fullmatch(r"[\w-]{11}", video):
        return None
    return video, _seconds((query.get("t") or query.get("start") or ["0"])[0])


def _seconds(text: str) -> float:
    if text.rstrip("s").isdigit():
        return float(text.rstrip("s"))
    units = {"h": 3600, "m": 60, "s": 1}
    return float(sum(int(n) * units[unit] for n, unit in re.findall(r"(\d+)([hms])", text)))
