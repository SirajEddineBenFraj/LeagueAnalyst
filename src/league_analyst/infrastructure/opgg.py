"""Asks OP.GG for ranked statistics, through the public service it runs for other programs.

No key is needed. Answers are kept for a day, which is about how often they change.
"""

import ast
import hashlib
import json
import time
import urllib.request
from collections.abc import Sequence
from http.client import HTTPException
from pathlib import Path
from typing import Any

ADDRESS = "https://mcp-api.op.gg/mcp"
TIMEOUT_SECONDS = 30
KEEP_SECONDS = 24 * 3600

type Json = dict[str, Any]


class OpGgError(RuntimeError):
    pass


class OpGg:
    def __init__(self, folder: Path, address: str = ADDRESS) -> None:
        self._folder = folder
        self._address = address

    def best_players(self, champion: str, region: str = "KR") -> list[tuple[str, str]]:
        """The names and tags of the best players of a champion, in Master and above."""
        fields = ["leaderboard[].rank", "leaderboard[].summoner.{game_name,tagline}"]
        answer = self.ask(
            "lol_list_champion_leaderboard",
            {"region": region, "champion": code_name(champion), "desired_output_fields": fields},
        )
        players = [entry["summoner"] for entry in answer["leaderboard"]]
        return [(player["game_name"], player["tagline"]) for player in players]

    def ask(self, tool: str, arguments: Json) -> Json:
        question = json.dumps([tool, arguments], sort_keys=True)
        file = self._folder / f"{hashlib.sha256(question.encode()).hexdigest()[:24]}.json"
        if file.is_file() and time.time() - file.stat().st_mtime < KEEP_SECONDS:
            return dict(json.loads(file.read_text(encoding="utf-8")))
        try:
            answer = read_answer(self._post(tool, arguments))
        except (OpGgError, ValueError, SyntaxError) as error:
            if file.is_file():
                # Yesterday's numbers beat none.
                return dict(json.loads(file.read_text(encoding="utf-8")))
            raise OpGgError("OP.GG didn't answer. Try again in a minute") from error
        self._folder.mkdir(parents=True, exist_ok=True)
        file.write_text(json.dumps(answer), encoding="utf-8")
        return answer

    def _post(self, tool: str, arguments: Json) -> str:
        call = {"name": tool, "arguments": arguments}
        body = {"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": call}
        request = urllib.request.Request(
            self._address,
            json.dumps(body).encode(),
            {
                "Content-Type": "application/json",
                "Accept": "application/json, text/event-stream",
                "User-Agent": "LeagueAnalyst (local analysis tool)",
            },
        )
        try:
            with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
                text = response.read().decode()
        except (OSError, HTTPException) as error:
            raise OpGgError("OP.GG could not be reached") from error
        if not text.lstrip().startswith("{"):
            text = [line[5:] for line in text.splitlines() if line.startswith("data:")][-1]
        result = json.loads(text).get("result") or {}
        if result.get("isError") or not result.get("content"):
            raise OpGgError("OP.GG refused the question")
        return str(result["content"][0]["text"])


def code_name(champion: str) -> str:
    """OP.GG writes "Kai'Sa" as KAISA and "Xin Zhao" as XIN_ZHAO."""
    kept = "".join(letter for letter in champion if letter.isalnum() or letter == " ")
    return "_".join(kept.upper().split())


def read_answer(text: str) -> Json:
    """Reads both of its formats: JSON, and a list of classes followed by one big object."""
    if text.lstrip().startswith("{"):
        return dict(json.loads(text))
    classes: dict[str, list[str]] = {}
    lines = text.splitlines()
    for line in lines:
        if line.startswith("class "):
            name, _, fields = line.removeprefix("class ").partition(":")
            classes[name.strip()] = [field.strip() for field in fields.split(",")]
    start = next(i for i, line in enumerate(lines) if line and not line.startswith("class "))
    # Parsed and never run, so an answer cannot do anything here.
    tree = ast.parse("\n".join(lines[start:]).strip(), mode="eval")
    answer = _value(tree.body, classes)
    if not isinstance(answer, dict):
        raise ValueError("The answer is not an object")
    return answer


def _value(node: ast.expr, classes: dict[str, list[str]]) -> Any:
    match node:
        case ast.Constant(value):
            return value
        case ast.List(items) | ast.Tuple(items):
            return _values(items, classes)
        case ast.UnaryOp(ast.USub(), operand):
            return -_value(operand, classes)
        case ast.Call(ast.Name(name), arguments):
            return dict(zip(classes[name], _values(arguments, classes), strict=False))
        case ast.Name(name):
            return {"true": True, "false": False}.get(name.lower())
    raise ValueError("The answer has something unexpected in it")


def _values(nodes: Sequence[ast.expr], classes: dict[str, list[str]]) -> list[Any]:
    return [_value(node, classes) for node in nodes]
