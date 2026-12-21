"""The synchronised player: video, win probability, minimap and decisions in one view."""

import json
from pathlib import Path
from typing import Any

from league_analyst.application.review_vod import GameReport
from league_analyst.domain.draft import Side

TEMPLATE = Path(__file__).with_name("player.html")
HEIGHT = 820


def player_html(report: GameReport, video_link: str | None) -> str:
    page = TEMPLATE.read_text(encoding="utf-8")
    # "</script>" inside a team name or link must not end the script early.
    payload = json.dumps(player_data(report, video_link)).replace("<", "\\u003c")
    return page.replace("/*DATA*/", payload)


def player_data(report: GameReport, video_link: str | None) -> dict[str, Any]:
    return {
        "source": video_link,
        "teams": {side: report.draft.side(side).team for side in Side},
        "timeline": [
            {
                "video": snapshot.video_second,
                "clock": snapshot.clock,
                "win": round(chance, 3),
                "positions": [
                    {"champion": p.champion, "side": p.side, "x": round(p.x, 3), "y": round(p.y, 3)}
                    for p in snapshot.positions
                ],
            }
            | {side: vars(snapshot.side(side)) for side in Side}
            for snapshot, chance in zip(report.timeline, report.blue_win_probability, strict=True)
        ],
        "findings": [
            {
                "clock": finding.clock,
                "video": finding.video_second,
                "side": finding.side,
                "verdict": finding.verdict,
                "title": finding.title,
                "reason": finding.reason,
                "advice": finding.advice,
                "swing": finding.swing,
            }
            for finding in report.findings
        ],
    }
