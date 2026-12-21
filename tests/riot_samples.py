"""Builds small replay files and Riot timelines, in the same layout as the real ones."""

import json
import struct
from pathlib import Path
from typing import Any

MATCH_ID = "EUW1_1234567890"
CHAMPIONS = ("Gnar", "Vi", "Ahri", "Jinx", "Nami", "Jax", "Sejuani", "MonkeyKing", "Ashe", "Braum")
POSITIONS = ("TOP", "JUNGLE", "MIDDLE", "BOTTOM", "UTILITY")
MINUTES = 20


def write_replay(path: Path, *, old_format: bool = False, **changes: str) -> Path:
    rows = [
        {
            "NAME": f"Player {number}",
            "PUUID": f"account-{number}",
            "SKIN": champion,
            "TEAM": "100" if number < 5 else "200",
            "TEAM_POSITION": POSITIONS[number % 5],
            "WIN": "Win" if number < 5 else "Fail",
            "CHAMPIONS_KILLED": "4",
            "NUM_DEATHS": "2",
            "ASSISTS": "6",
            "GOLD_EARNED": "10000",
            "MINIONS_KILLED": "100",
            "NEUTRAL_MINIONS_KILLED": "20",
            "TOTAL_DAMAGE_DEALT_TO_CHAMPIONS": "14000",
            "VISION_SCORE": "20",
            **changes,
        }
        for number, champion in enumerate(CHAMPIONS)
    ]
    metadata = {"gameLength": MINUTES * 60_000, "statsJson": json.dumps(rows)}
    text = json.dumps(metadata, separators=(",", ":")).encode()
    if old_format:
        path.write_bytes(b"RIOT\x00\x00" + bytes(256) + text + b"\x91\x02encrypted")
    else:
        path.write_bytes(
            b"RIOT\x02\x0016.19.821.7343\x00encrypted\x91" + text + struct.pack("<I", len(text))
        )
    return path


def riot_match() -> dict[str, Any]:
    participants = [
        {
            "participantId": number + 1,
            "championName": champion,
            "teamId": 100 if number < 5 else 200,
        }
        for number, champion in enumerate(CHAMPIONS)
    ]
    bans = [{"championId": 266, "pickTurn": 1}, {"championId": -1, "pickTurn": 2}]
    teams = [{"teamId": 100, "bans": bans}, {"teamId": 200, "bans": []}]
    return {"info": {"participants": participants, "teams": teams}}


def riot_timeline() -> dict[str, Any]:
    """Even until 10:20, when Vi and Gnar kill Ahri's opponent MonkeyKing, then blue takes Baron."""
    kill = {
        "type": "CHAMPION_KILL",
        "timestamp": 620_500,
        "killerId": 2,
        "victimId": 8,
        "assistingParticipantIds": [1],
        "bounty": 300,
        "shutdownBounty": 500,
        "position": {"x": 7410, "y": 7440},
    }
    baron = {
        "type": "ELITE_MONSTER_KILL",
        "timestamp": 640_000,
        "killerId": 2,
        "killerTeamId": 100,
        "monsterType": "BARON_NASHOR",
        "position": {"x": 5007, "y": 10471},
    }
    tower = {
        "type": "BUILDING_KILL",
        "timestamp": 900_000,
        "killerId": 0,
        "teamId": 100,
        "buildingType": "TOWER_BUILDING",
        "position": {"x": 981, "y": 10441},
    }
    ward = {"type": "WARD_PLACED", "timestamp": 5_000, "creatorId": 1, "wardType": "YELLOW_TRINKET"}
    events = {0: [ward], 11: [kill, baron], 15: [tower]}
    frames = []
    for minute in range(MINUTES + 1):
        players = {}
        for number in range(1, 11):
            bonus = 800 if number == 2 and minute >= 11 else 0
            corner = 1000 if number <= 5 else 13_800
            players[str(number)] = {
                "totalGold": 500 + 400 * minute + bonus,
                "minionsKilled": 7 * minute,
                "jungleMinionsKilled": 0,
                "level": min(18, 1 + minute),
                "position": {"x": corner, "y": corner},
            }
        frames.append(
            {
                "timestamp": minute * 60_000,
                "participantFrames": players,
                "events": events.get(minute, []),
            }
        )
    return {"info": {"frameInterval": 60_000, "frames": frames}}
