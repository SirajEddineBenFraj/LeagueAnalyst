"""Where a broadcast puts things on screen. Every tournament has its own file in `layouts/`."""

from dataclasses import dataclass
from typing import NamedTuple

import cv2
import numpy as np
from numpy.typing import NDArray

type Frame = NDArray[np.uint8]

REFERENCE_WIDTH = 1920


class Box(NamedTuple):
    """In pixels of a 1920x1080 frame. Other sizes are scaled."""

    x: int
    y: int
    width: int
    height: int

    def shifted_down(self, pixels: int) -> "Box":
        return self._replace(y=self.y + pixels)

    def cut(self, frame: Frame) -> Frame:
        """Returns the area at its reference size, whatever the size of the video."""
        scale = frame.shape[1] / REFERENCE_WIDTH
        left, top = round(self.x * scale), round(self.y * scale)
        right, bottom = round((self.x + self.width) * scale), round((self.y + self.height) * scale)
        cut = frame[top:bottom, left:right]
        if cut.shape[:2] == (self.height, self.width):
            return cut
        return resize(cut, self.width, self.height)


@dataclass(frozen=True)
class BroadcastLayout:
    blue_towers: Box
    blue_gold: Box
    blue_kills: Box
    red_kills: Box
    red_gold: Box
    red_towers: Box
    clock: Box
    blue_dragons: Box
    red_dragons: Box
    blue_portraits: Box
    """The top laner's portrait. The other four sit below it."""
    red_portraits: Box
    portrait_spacing: int
    minimap: Box


def resize(image: Frame, width: int, height: int) -> Frame:
    shrinking = image.shape[0] > height
    method = cv2.INTER_AREA if shrinking else cv2.INTER_CUBIC
    return np.asarray(cv2.resize(image, (width, height), interpolation=method), dtype=np.uint8)
