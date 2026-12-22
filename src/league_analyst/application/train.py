"""Learns from past professional games."""

import math
from collections import Counter, defaultdict
from collections.abc import Collection, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime

from league_analyst.application.ports import BenchmarkSource, MatchHistory, ModelFitter
from league_analyst.domain.draft import Action, Draft, Role, Side, TeamDraft, draft_order
from league_analyst.domain.draft_habits import CHECKED_GUESSES, DraftHabits, HabitQuality
from league_analyst.domain.draft_history import DraftHistory
from league_analyst.domain.draft_timing import TimingHistory
from league_analyst.domain.logistic import LogisticModel, ModelQuality, Promise
from league_analyst.domain.match import Match
from league_analyst.domain.players import Benchmarks
from league_analyst.domain.win_probability import gold_feature

WARM_UP_SHARE = 0.2
HELD_OUT_SHARE = 0.2
MINIMUM_GAMES = 100
PROMISE_GAMES = 30
"""Fewer than this would show luck instead of the model."""
CHECKED_DRAFTS = 300
"""Enough to be right within three points, and it keeps training under a minute."""

type Example = tuple[Sequence[float], bool]


class NotEnoughGamesError(ValueError):
    pass


@dataclass(frozen=True)
class Knowledge:
    history: DraftHistory
    draft_model: LogisticModel
    draft_quality: ModelQuality
    win_model: LogisticModel
    win_quality: ModelQuality
    benchmarks: Benchmarks
    habits: DraftHabits = field(default_factory=DraftHabits)
    habit_quality: HabitQuality = field(default_factory=HabitQuality)
    timing: TimingHistory = field(default_factory=TimingHistory)
    newest: datetime | None = None


class TrainModels:
    def __init__(
        self, source: MatchHistory, benchmarks: BenchmarkSource, fitter: ModelFitter
    ) -> None:
        self._source = source
        self._benchmarks = benchmarks
        self._fitter = fitter

    def __call__(self) -> Knowledge:
        # The same game can be in two files. Learning it twice would make the check too kind.
        games = {match.game_id: match for match in self._source.matches()}
        matches = sorted(games.values(), key=lambda match: match.played_at)
        if len(matches) < MINIMUM_GAMES:
            raise NotEnoughGamesError(
                f"Found {len(matches)} complete games, but at least {MINIMUM_GAMES} are needed"
            )
        history = DraftHistory()
        drafts: list[Example] = []
        for match in matches:
            drafts.append((history.features(match.draft).as_row(), match.blue_won))
            history.learn(match)
        moments: list[Example] = [
            (gold_feature(point.minute, point.gold_lead), match.blue_won)
            for match in matches
            for point in match.checkpoints
        ]
        if not moments:
            raise NotEnoughGamesError("None of these games has gold numbers by minute")
        draft_model, draft_quality = fit_and_check(
            drafts[int(len(drafts) * WARM_UP_SHARE) :], self._fitter
        )
        expected = [draft_model.probability(row) for row, _ in drafts]
        return Knowledge(
            history,
            draft_model,
            draft_quality,
            *fit_and_check(moments, self._fitter),
            self._benchmarks.benchmarks(),
            *learn_habits(matches),
            learn_timing(matches, expected),
            matches[-1].played_at,
        )


def learn_timing(matches: Sequence[Match], expected: Sequence[float]) -> TimingHistory:
    """Measures on the most recent games, then learns those too."""
    split = int(len(matches) * (1 - HELD_OUT_SHARE))
    timing = TimingHistory()
    for match, chance in zip(matches[:split], expected, strict=False):
        timing.learn(match, chance)
    timing.check(matches[:split], matches[split:])
    for match, chance in zip(matches[split:], expected[split:], strict=True):
        timing.learn(match, chance)
    return timing


def learn_habits(matches: Sequence[Match]) -> tuple[DraftHabits, HabitQuality]:
    """Learns draft by draft, and guesses some of the newest ones before learning them."""
    drafts = [match for match in matches if match.moves]
    newest = int(len(drafts) * (1 - HELD_OUT_SHARE))
    every = max(1, (len(drafts) - newest) // CHECKED_DRAFTS)
    habits, checked = DraftHabits(), 0
    right: Counter[Action] = Counter()
    made: Counter[Action] = Counter()
    used: dict[tuple[date, frozenset[str]], set[str]] = defaultdict(set)
    for number, match in enumerate(drafts):
        # Champions from earlier in the series are gone, and the draft room knows that too.
        teams = frozenset((match.draft.blue.team, match.draft.red.team))
        series = used[match.played_at.date(), teams]
        if number >= newest and number % every == 0:
            checked += 1
            for action, was_right in _guess_draft(habits, match, series):
                made[action] += 1
                right[action] += was_right
        series.update(match.draft.blue.picks.values(), match.draft.red.picks.values())
        habits.learn(match)
    share = {action: right[action] / (made[action] or 1) for action in Action}
    return habits, HabitQuality(checked, share[Action.BAN], share[Action.PICK])


def _guess_draft(
    habits: DraftHabits, match: Match, used: Collection[str]
) -> Iterator[tuple[Action, bool]]:
    picks: dict[Side, dict[Role, str]] = {side: {} for side in Side}
    gone = set(used)
    turns = draft_order(match.first_pick)
    for (action, side), champion in zip(turns, match.moves, strict=True):
        if champion not in gone:
            known = (
                TeamDraft(t.team, picks[s], t.players) for s in Side for t in [match.draft.side(s)]
            )
            guesses = habits.guess(Draft(*known), side, action, gone)[:CHECKED_GUESSES]
            yield action, champion in {guess.champion for guess in guesses}
        gone.add(champion)
        if action is Action.PICK:
            lineup = match.draft.side(side).picks
            picks[side][next(role for role in lineup if lineup[role] == champion)] = champion


def fit_and_check(
    examples: Sequence[Example], fitter: ModelFitter
) -> tuple[LogisticModel, ModelQuality]:
    """Measures on the most recent games, then fits again on all of them."""
    split = int(len(examples) * (1 - HELD_OUT_SHARE))
    trial = _fit(examples[:split], fitter)
    average = math.fsum(won for _, won in examples[:split]) / split
    held_out = [(trial.probability(row), won) for row, won in examples[split:]]
    quality = ModelQuality(
        games=len(held_out),
        accuracy=sum((p > 0.5) == won for p, won in held_out) / len(held_out),
        log_loss=_log_loss(held_out),
        baseline_log_loss=_log_loss([(average, won) for _, won in held_out]),
        promises=tuple(_promises(held_out)),
    )
    return _fit(examples, fitter), quality


def _promises(predictions: Sequence[tuple[float, bool]]) -> Iterator[Promise]:
    steps: dict[int, list[tuple[float, bool]]] = defaultdict(list)
    for chance, won in predictions:
        steps[min(int(chance * 10), 9)].append((chance, won))
    for _, found in sorted(steps.items()):
        if len(found) >= PROMISE_GAMES:
            said, happened = (math.fsum(column) / len(found) for column in zip(*found, strict=True))
            yield Promise(said, happened, len(found))


def _fit(examples: Sequence[Example], fitter: ModelFitter) -> LogisticModel:
    return fitter.fit([row for row, _ in examples], [won for _, won in examples])


def _log_loss(predictions: Sequence[tuple[float, bool]]) -> float:
    return -math.fsum(math.log(p if won else 1 - p) for p, won in predictions) / len(predictions)
