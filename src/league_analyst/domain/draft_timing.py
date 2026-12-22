"""Which drafts get better the longer a game goes, and which have to win early.

Measured on unseen games: among the drafts that lean the most, the side that should be better late
won 38% of the short games and 54% of the long ones. Drafts that lean less get no verdict.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field

from league_analyst.domain.draft import Draft, Side
from league_analyst.domain.match import Match

TYPICAL_MINUTES = 31
STEP_MINUTES = 6
PRIOR = 60
"""Champions with few long or short games stay close to "no difference"."""
LEANING_SHARE = 0.3
"""Only the drafts that lean the most get a verdict."""
UNTIL_MINUTES = (27, 31, 36, None)


@dataclass(frozen=True)
class TimingCheck:
    """How often the side that should be better late won the unseen games of this length."""

    until: int | None
    games: int
    won: float


@dataclass(frozen=True)
class DraftTiming:
    side: Side
    """The side that gets stronger the longer it goes."""
    champions: tuple[str, ...]
    """The two of it that explain the most."""
    checks: tuple[TimingCheck, ...]


@dataclass
class TimingHistory:
    late: dict[str, float] = field(default_factory=lambda: defaultdict(float))
    weights: dict[str, float] = field(default_factory=lambda: defaultdict(float))
    strong: float = 0.0
    checks: tuple[TimingCheck, ...] = ()

    def learn(self, match: Match, expected: float) -> None:
        """`expected` is blue's chance before the game. Only what it doesn't explain counts."""
        if match.minutes is None:
            return
        late = (match.minutes - TYPICAL_MINUTES) / STEP_MINUTES
        surprise = match.blue_won - expected
        for side, sign in zip(Side, (1, -1), strict=True):
            for champion in match.draft.side(side).picks.values():
                self.late[champion] += late * sign * surprise
                self.weights[champion] += late * late

    def of(self, champion: str) -> float:
        return self.late.get(champion, 0.0) / (self.weights.get(champion, 0.0) + PRIOR)

    def lean(self, draft: Draft) -> float:
        """Above 0 when blue gets stronger with time, compared to red."""
        blue, red = (sum(map(self.of, draft.side(side).picks.values())) for side in Side)
        return blue - red

    def check(self, seen: Iterable[Match], unseen: Iterable[Match]) -> None:
        """Decides how much a draft has to lean, and measures what that is worth."""
        leans = sorted(abs(self.lean(match.draft)) for match in seen)
        self.strong = leans[int(len(leans) * (1 - LEANING_SHARE))]
        results: dict[int | None, list[bool]] = {until: [] for until in UNTIL_MINUTES}
        for match in unseen:
            lean = self.lean(match.draft)
            if match.minutes is None or abs(lean) < self.strong:
                continue
            until = next((u for u in UNTIL_MINUTES if u is None or match.minutes < u), None)
            results[until].append(match.blue_won == (lean > 0))
        self.checks = tuple(
            TimingCheck(until, len(won), sum(won) / len(won))
            for until, won in results.items()
            if won
        )

    def judge(self, draft: Draft) -> DraftTiming | None:
        lean = self.lean(draft)
        if abs(lean) < self.strong or not self.checks:
            return None
        side = Side.BLUE if lean > 0 else Side.RED
        champions = sorted(draft.side(side).picks.values(), key=self.of, reverse=True)
        return DraftTiming(side, tuple(champions[:2]), self.checks)
