"""Recognises the ten champions from their scoreboard portraits, which are in role order."""

import numpy as np
from numpy.typing import NDArray
from scipy.optimize import linear_sum_assignment

from league_analyst.domain.draft import Role, Side
from league_analyst.infrastructure.champions import ChampionCatalog
from league_analyst.infrastructure.layout import BroadcastLayout, Frame, resize

MARGIN = 3
# The level, bounty and death timer cover the lower part of a portrait.
VISIBLE_SHARE = 0.7
LOWEST_SCORE = 0.5


class DraftNotRecognisedError(ValueError):
    pass


class PortraitReader:
    def __init__(self, layout: BroadcastLayout, catalog: ChampionCatalog) -> None:
        self._layout = layout
        self._names = list(catalog.names.values())
        self._size = layout.blue_portraits.width
        self._icons = np.stack([self._icon(catalog.icon(key)) for key in catalog.names])
        self._scores = np.zeros((len(Side) * len(Role), len(self._names)))
        self._frames = 0

    def look(self, frame: Frame) -> None:
        """Adds one frame of evidence."""
        for slot, portrait in enumerate(self._portraits(frame)):
            self._scores[slot] += self._compare(portrait)
        self._frames += 1

    def draft(self) -> dict[Side, dict[Role, str]]:
        if not self._frames:
            raise DraftNotRecognisedError("No frame showed the champion portraits")
        slots, champions = linear_sum_assignment(self._scores, maximize=True)
        weakest = float(self._scores[slots, champions].min() / self._frames)
        if weakest < LOWEST_SCORE:
            raise DraftNotRecognisedError(
                f"The champion portraits could not be recognised (best match {weakest:.0%}). "
                "Pass both drafts yourself with --blue and --red"
            )
        names = [self._names[champion] for champion in champions]
        per_team = len(Role)
        return {
            Side.BLUE: dict(zip(Role, names[:per_team], strict=True)),
            Side.RED: dict(zip(Role, names[per_team:], strict=True)),
        }

    def _portraits(self, frame: Frame) -> list[Frame]:
        layout = self._layout
        return [
            first.shifted_down(row * layout.portrait_spacing).cut(frame)
            for first in (layout.blue_portraits, layout.red_portraits)
            for row in range(len(Role))
        ]

    def _icon(self, icon: Frame) -> NDArray[np.float64]:
        small = resize(icon, self._size, self._size)
        inner = small[MARGIN:-MARGIN, MARGIN:-MARGIN]
        return _normalise(inner[: self._visible_rows()])

    def _compare(self, portrait: Frame) -> NDArray[np.float64]:
        """The best match over small shifts, since layouts are never pixel perfect."""
        rows, columns = self._visible_rows(), self._size - 2 * MARGIN
        shifted = np.stack(
            [
                _normalise(portrait[top : top + rows, left : left + columns])
                for top in range(2 * MARGIN + 1)
                for left in range(2 * MARGIN + 1)
            ]
        )
        return np.asarray((self._icons @ shifted.T).max(axis=1), dtype=np.float64)

    def _visible_rows(self) -> int:
        return round((self._size - 2 * MARGIN) * VISIBLE_SHARE)


def _normalise(image: Frame) -> NDArray[np.float64]:
    """With this, multiplying two images gives 1 for a perfect match and about 0 for no match."""
    values = image.astype(np.float64).ravel()
    values -= values.mean()
    return values / (np.linalg.norm(values) or 1.0)
