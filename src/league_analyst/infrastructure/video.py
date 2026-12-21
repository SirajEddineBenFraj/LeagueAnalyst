"""Takes still frames out of a video file."""

from collections.abc import Iterator
from pathlib import Path

import cv2
import numpy as np

from league_analyst.infrastructure.layout import Frame


class VideoError(ValueError):
    pass


class Video:
    def __init__(self, path: Path) -> None:
        if not path.is_file():
            raise VideoError(f"There is no video at {path}")
        self._path = path
        capture = self._open()
        self._fps = capture.get(cv2.CAP_PROP_FPS)
        self.duration = capture.get(cv2.CAP_PROP_FRAME_COUNT) / self._fps if self._fps else 0.0
        capture.release()
        if self.duration <= 0:
            raise VideoError(f"{path.name} has no readable length. Convert it to MP4 first")

    def frames(self, start: float, end: float, step: float) -> Iterator[tuple[float, Frame]]:
        """One frame every `step` seconds, with its time in the video.

        Skipped frames are still decoded, which is quicker than seeking for steps this short.
        """
        capture = self._open()
        try:
            index = round(start * self._fps)
            capture.set(cv2.CAP_PROP_POS_FRAMES, index)
            wanted = start
            while wanted < end:
                while index < round(wanted * self._fps):
                    if not capture.grab():
                        return
                    index += 1
                found, frame = capture.read()
                if not found:
                    return
                yield index / self._fps, np.asarray(frame, dtype=np.uint8)
                index += 1
                wanted += step
        finally:
            capture.release()

    def _open(self) -> cv2.VideoCapture:
        capture = cv2.VideoCapture(str(self._path))
        if not capture.isOpened():
            raise VideoError(f"{self._path.name} could not be opened as a video")
        return capture
