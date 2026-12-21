"""Reads the scoreboard with OCR."""

import numpy as np
from rapidocr import RapidOCR

from league_analyst.domain.draft import Side
from league_analyst.domain.hud import (
    HudReading,
    TeamReading,
    parse_clock_and_kills,
    parse_gold_and_towers,
)
from league_analyst.infrastructure.layout import Box, BroadcastLayout, Frame, resize

TEXT_HEIGHT = 48
ICON_BRIGHTNESS = 110
SMALLEST_ICON = 8


class HudReader:
    def __init__(self, layout: BroadcastLayout) -> None:
        self._layout = layout
        self._ocr = RapidOCR(params={"Global.log_level": "critical"})

    def read(self, video_second: float, frame: Frame) -> HudReading:
        layout = self._layout
        blue_top = parse_clock_and_kills(self._text(frame, layout.clock, layout.blue_kills))
        if blue_top is None:
            return HudReading(video_second, None, TeamReading(), TeamReading())
        red_top = parse_clock_and_kills(self._text(frame, layout.clock, layout.red_kills))
        return HudReading(
            video_second,
            clock=blue_top[0],
            blue=self._team(frame, Side.BLUE, blue_top[1]),
            red=self._team(frame, Side.RED, red_top[1] if red_top else None),
        )

    def _team(self, frame: Frame, side: Side, kills: int | None) -> TeamReading:
        gold_box: Box = getattr(self._layout, f"{side}_gold")
        towers_box: Box = getattr(self._layout, f"{side}_towers")
        dragons_box: Box = getattr(self._layout, f"{side}_dragons")
        gold, towers = parse_gold_and_towers(self._text(frame, gold_box, towers_box)) or (None,) * 2
        return TeamReading(gold, kills, towers, count_icons(dragons_box.cut(frame)))

    def _text(self, frame: Frame, first: Box, second: Box) -> str:
        """Reads two areas as one line. On its own, a single 7 in this font is read as a 1."""
        line = np.hstack(
            [
                resize(box.cut(frame), round(box.width * TEXT_HEIGHT / box.height), TEXT_HEIGHT)
                for box in (first, second)
            ]
        )
        found = self._ocr(line, use_det=False, use_cls=False, use_rec=True)
        return found.txts[0] if found.txts else ""


def count_icons(strip: Frame) -> int:
    """Counts bright shapes separated by dark gaps."""
    lit = (strip.max(axis=2) > ICON_BRIGHTNESS).sum(axis=0) >= 2
    edges = np.flatnonzero(np.diff(np.concatenate(([0], lit.astype(int), [0]))))
    return sum(int(end - start) >= SMALLEST_ICON for start, end in edges.reshape(-1, 2))
