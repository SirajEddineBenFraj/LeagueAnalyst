"""Asks Leaguepedia (lol.fandom.com) for professional games, through its public data interface.

The wiki stores Riot's own data for official games, and links to the broadcast of nearly all of
them. Its text is licensed CC BY-SA 3.0. Everything is kept after the first time, and questions
are spaced out, because the wiki is run by volunteers.
"""

import gzip
import json
import threading
import time
import urllib.request
from collections.abc import Sequence
from http.client import HTTPException
from pathlib import Path
from typing import Any
from urllib.parse import urlencode

from league_analyst.domain.vod import Pause, Vod, find_vod

ADDRESS = "https://lol.fandom.com/api.php"
AGENT = "LeagueAnalyst (local analysis tool)"
TIMEOUT_SECONDS = 40
SECONDS_BETWEEN_QUESTIONS = 1.0
MOST_ROWS = 500
GAMES_PER_QUESTION = 40
# The wiki allows few questions in a row, and says so. Waiting is part of using it.
WAITS_WHEN_BUSY = (8, 20, 35)
VIDEO_FIELDS = {"MatchScheduleGame": "Vod,VodPB,VodGameStart", "ScoreboardGames": "VOD=Vod"}

type Json = dict[str, Any]


class LeaguepediaError(RuntimeError):
    pass


class Leaguepedia:
    def __init__(self, folder: Path, address: str = ADDRESS, patience: float = 1.0) -> None:
        """`patience` scales every wait, so tests don't have to sit through them."""
        self._folder = folder
        self._address = address
        self._patience = patience
        self._spacing = SECONDS_BETWEEN_QUESTIONS * patience
        self._last_question = 0.0
        self._one_at_a_time = threading.Lock()

    @property
    def folder(self) -> Path:
        return self._folder

    def match(self, game_id: str) -> tuple[Json, Json] | None:
        """Riot's match and timeline, or None for games Riot shares no data for."""
        file = self._match_file(game_id)
        if not file.is_file():
            self.collect(game_id)
        if not file.is_file():
            return None
        saved = json.loads(gzip.decompress(file.read_bytes()))
        return saved["match"], saved["timeline"]

    def collect(self, *game_ids: str) -> int:
        """Saves the data of a few games with one question. Says how many had any."""
        pages = self._pages(
            *(page for name in game_ids for page in (f"V5 data:{name}", f"V5 data:{name}/Timeline"))
        )
        found = 0
        for game_id in game_ids:
            parts = [pages.get(f"V5 data:{game_id}{end}") for end in ("", "/Timeline")]
            if not all(parts):
                continue
            match, timeline = ({"info": json.loads(part or "")} for part in parts)
            self._folder.mkdir(parents=True, exist_ok=True)
            content = json.dumps({"match": match, "timeline": timeline}).encode()
            self._match_file(game_id).write_bytes(gzip.compress(content))
            found += 1
        return found

    def has_match(self, game_id: str) -> bool:
        return self._match_file(game_id).is_file()

    def _match_file(self, game_id: str) -> Path:
        return self._folder / f"{_safe(game_id)}.json.gz"

    def videos(self, *game_ids: str) -> dict[str, Json]:
        """Links to each game's draft, to its start, and to the game in general."""
        found: dict[str, Json] = {}
        for game_id in game_ids:
            file = self._video_file(game_id)
            if file.is_file():
                found[game_id] = dict(json.loads(file.read_text(encoding="utf-8")))
        for table, fields in VIDEO_FIELDS.items():
            wanted = [game_id for game_id in game_ids if not found.get(game_id)]
            for start in range(0, len(wanted), GAMES_PER_QUESTION):
                names = ",".join(f'"{_safe(name)}"' for name in wanted[start:][:GAMES_PER_QUESTION])
                rows = self.query(
                    table,
                    f"RiotPlatformGameId=game,{fields}",
                    f"RiotPlatformGameId IN ({names})",
                    rows=GAMES_PER_QUESTION * 2,
                )
                for row in rows:
                    game_id = row.pop("game")
                    links = {name: link for name, link in row.items() if link}
                    if links:
                        found.setdefault(game_id, {}).update(links)
                        self._folder.mkdir(parents=True, exist_ok=True)
                        text = json.dumps(found[game_id])
                        self._video_file(game_id).write_text(text, encoding="utf-8")
        return found

    def _video_file(self, game_id: str) -> Path:
        return self._folder / f"{_safe(game_id)}.video.json"

    def query(
        self, table: str, fields: str, where: str, order: str = "", rows: int = 50, skip: int = 0
    ) -> list[Json]:
        question = {
            "action": "cargoquery",
            "tables": table,
            "fields": fields,
            "where": where,
            "limit": min(rows, MOST_ROWS),
            "offset": skip,
        }
        if order:
            question["order_by"] = order
        answer = self._ask(question)
        return [dict(row["title"]) for row in answer.get("cargoquery", [])]

    def _pages(self, *titles: str) -> dict[str, str]:
        question = {
            "action": "query",
            "prop": "revisions",
            "rvprop": "content",
            "rvslots": "main",
            "formatversion": 2,
            "titles": "|".join(titles),
        }
        pages = self._ask(question)["query"]["pages"]
        # The wiki writes underscores in titles as spaces.
        names = {title.replace("_", " "): title for title in titles}
        return {
            names[page["title"]]: page["revisions"][0]["slots"]["main"]["content"]
            for page in pages
            if not page.get("missing") and page["title"] in names
        }

    def _ask(self, question: Json) -> Json:
        with self._one_at_a_time:
            for wait in (*WAITS_WHEN_BUSY, None):
                answer = self._ask_once(question)
                problem = answer.get("error")
                if not problem:
                    return answer
                if problem.get("code") != "ratelimited":
                    raise LeaguepediaError(f"Leaguepedia refused: {problem.get('info', '')}")
                if wait:
                    time.sleep(wait * self._patience)
        raise LeaguepediaError("Leaguepedia is busy. Try again in a minute")

    def _ask_once(self, question: Json) -> Json:
        time.sleep(max(0.0, self._last_question + self._spacing - time.monotonic()))
        request = urllib.request.Request(
            f"{self._address}?{urlencode({'format': 'json', **question})}",
            headers={"User-Agent": AGENT, "Accept-Encoding": "gzip"},
        )
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                content = response.read()
                if response.headers.get("Content-Encoding") == "gzip":
                    content = gzip.decompress(content)
                return dict(json.loads(content))
        except (OSError, HTTPException, json.JSONDecodeError) as error:
            problem = "Leaguepedia didn't answer. Try again in a minute"
            raise LeaguepediaError(problem) from error
        finally:
            self._last_question = time.monotonic()


def vod_from(links: Json, pauses: Sequence[Pause]) -> Vod | None:
    return find_vod(links.get("VodPB"), links.get("VodGameStart"), links.get("Vod"), pauses)


def _safe(text: str) -> str:
    """Leaves nothing that could end a quote in a question, or leave the folder."""
    return "".join(letter for letter in text if letter.isalnum() or letter in "_- ")
