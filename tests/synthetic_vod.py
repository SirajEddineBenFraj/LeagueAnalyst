"""Draws a fake broadcast, so the whole pipeline can be tested without real footage.

Run `python -m tests.synthetic_vod vods/demo.mp4` for a longer demo with real champion icons.
"""

import json
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from league_analyst.domain.draft import Role, Side
from league_analyst.infrastructure.champions import ChampionCatalog
from league_analyst.infrastructure.json_store import JsonStore
from league_analyst.infrastructure.layout import Box, BroadcastLayout, Frame, resize

LAYOUT = JsonStore(BroadcastLayout, Path(__file__).parents[1] / "layouts" / "worlds-2026.json")
DRAGON_COLOUR = (120, 200, 90)


@dataclass(frozen=True)
class Moment:
    """What the scoreboard shows. A clock of None stands for the draft or a replay."""

    clock: int | None
    gold: tuple[int, int] = (2500, 2500)
    kills: tuple[int, int] = (0, 0)
    towers: tuple[int, int] = (0, 0)
    dragons: tuple[int, int] = (0, 0)
    spots: tuple[tuple[str, Side, float, float], ...] = ()


def make_icons(folder: Path, names: Sequence[str]) -> ChampionCatalog:
    """Random but distinct icons, in the same files as the real ones."""
    folder.mkdir(parents=True, exist_ok=True)
    for seed, name in enumerate(names):
        blocks = np.random.default_rng(seed).integers(0, 255, (6, 6, 3), dtype=np.uint8)
        icon = cv2.resize(blocks, (128, 128), interpolation=cv2.INTER_CUBIC)
        cv2.imwrite(str(folder / f"{name}.png"), icon)
    listing = {"data": {name: {"name": name} for name in names}}
    (folder / "champion.json").write_text(json.dumps(listing), encoding="utf-8")
    return ChampionCatalog.load(folder)


class BroadcastPainter:
    def __init__(self, catalog: ChampionCatalog, picks: dict[Side, dict[Role, str]]) -> None:
        self._layout = LAYOUT.load()
        keys = {name: key for key, name in catalog.names.items()}
        self._icons = {
            champion: catalog.icon(keys[champion])
            for team in picks.values()
            for champion in team.values()
        }
        self._picks = picks

    def paint(self, moment: Moment) -> Frame:
        frame = np.full((1080, 1920, 3), (40, 60, 45), dtype=np.uint8)
        if moment.clock is None:
            return frame
        frame[14:108, 460:1460] = 15
        canvas = Image.fromarray(frame)
        draw = ImageDraw.Draw(canvas)
        layout = self._layout
        self._write(draw, layout.clock, f"{moment.clock // 60:02}:{moment.clock % 60:02}")
        for index, side in enumerate(Side):
            self._write(draw, getattr(layout, f"{side}_kills"), str(moment.kills[index]))
            self._write(draw, getattr(layout, f"{side}_towers"), str(moment.towers[index]))
            gold = f"{moment.gold[index] / 1000:.1f}K"
            self._write(draw, getattr(layout, f"{side}_gold"), gold)
            strip: Box = getattr(layout, f"{side}_dragons")
            for number in range(moment.dragons[index]):
                left, top = strip.x + 7 + number * 29, strip.y + 5
                draw.rectangle((left, top, left + 16, top + 16), fill=DRAGON_COLOUR)
        frame = np.array(canvas, dtype=np.uint8)
        self._draw_portraits(frame)
        self._draw_minimap(frame, moment)
        return frame

    @staticmethod
    def _write(draw: ImageDraw.ImageDraw, box: Box, text: str) -> None:
        centre = (box.x + box.width / 2, box.y + box.height / 2)
        size = box.height * 0.9 if len(text) < 5 else box.width / len(text) * 1.75
        font = ImageFont.load_default(size=size)
        draw.text(centre, text, font=font, anchor="mm", fill=(235, 235, 235))

    def _draw_portraits(self, frame: Frame) -> None:
        for side in Side:
            first: Box = getattr(self._layout, f"{side}_portraits")
            for row, champion in enumerate(self._picks[side].values()):
                box = first.shifted_down(row * self._layout.portrait_spacing)
                icon = resize(self._icons[champion], box.width, box.height)
                frame[box.y : box.y + box.height, box.x : box.x + box.width] = icon

    def _draw_minimap(self, frame: Frame, moment: Moment) -> None:
        box = self._layout.minimap
        frame[box.y : box.y + box.height, box.x : box.x + box.width] = (70, 90, 80)
        for champion, side, x, y in moment.spots:
            centre = round(box.x + x * box.width), round(box.y + y * box.height)
            icon = resize(self._icons[champion], 24, 24)
            disc = np.zeros((24, 24), dtype=np.uint8)
            cv2.circle(disc, (12, 12), 11, 255, -1)
            top = min(max(centre[1] - 12, box.y), box.y + box.height - 24)
            left = min(max(centre[0] - 12, box.x), box.x + box.width - 24)
            area = frame[top : top + 24, left : left + 24]
            area[disc > 0] = icon[disc > 0]
            colour = (230, 160, 40) if side is Side.BLUE else (50, 50, 230)
            cv2.circle(frame, (left + 12, top + 12), 12, colour, 2)


def write_video(path: Path, frames: Iterator[Frame]) -> None:
    """One frame per second, at 1280x720 to stay small."""
    path.parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter.fourcc(*"mp4v"), 1, (1280, 720))
    for frame in frames:
        writer.write(cv2.resize(frame, (1280, 720), interpolation=cv2.INTER_AREA))
    writer.release()
