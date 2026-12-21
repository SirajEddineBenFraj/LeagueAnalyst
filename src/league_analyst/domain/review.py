"""Judges decisions. Every rule is a class of its own: to add one, write it and list it in RULES.

A tournament broadcast has no voice chat and shows one part of the map at a time, so a rule says
"questionable, because", and never "wrong".
"""

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import Protocol

from league_analyst.domain.draft import Side
from league_analyst.domain.events import OBJECTIVES, Event, find_events
from league_analyst.domain.fights import Fight, find_fights
from league_analyst.domain.timeline import Snapshot, snapshot_at
from league_analyst.domain.win_probability import WinProbability

CLEAR_WIN = 2
SETTLING_SECONDS = 10


class Verdict(StrEnum):
    GOOD = "good"
    QUESTIONABLE = "questionable"


@dataclass(frozen=True)
class Finding:
    clock: int
    video_second: float
    side: Side
    verdict: Verdict
    title: str
    reason: str
    advice: str
    swing: float
    """How far this team's win probability moved, from just before to just after."""


@dataclass(frozen=True)
class Game:
    timeline: Sequence[Snapshot]
    events: Sequence[Event]
    fights: Sequence[Fight]
    win: WinProbability

    @classmethod
    def from_timeline(cls, timeline: Sequence[Snapshot], win: WinProbability) -> "Game":
        events = tuple(find_events(timeline))
        return cls(timeline, events, tuple(find_fights(events)), win)

    def objectives(self, side: Side, start: float, end: float) -> list[Event]:
        return [
            event
            for event in self.events
            if event.kind in OBJECTIVES and event.side is side and start <= event.clock <= end
        ]

    def finding(
        self,
        side: Side,
        verdict: Verdict,
        span: tuple[Snapshot, Snapshot],
        title: str,
        reason: str,
        advice: str,
    ) -> Finding:
        before, after = span
        settled = snapshot_at(self.timeline, after.clock + SETTLING_SECONDS)
        swing = self.win.change(side, before, settled)
        return Finding(
            before.clock, before.video_second, side, verdict, title, reason, advice, swing
        )


class Rule(Protocol):
    def review(self, game: Game) -> Iterable[Finding]: ...


class NumbersRule:
    """Looks at who had more people there. That was knowable, so the result doesn't matter."""

    def review(self, game: Game) -> Iterator[Finding]:
        for fight in game.fights:
            presence = fight.presence
            if presence is None:
                continue
            for side in Side:
                if not presence.is_outnumbered(side):
                    continue
                ours, theirs = presence.present[side], presence.present[side.opponent]
                span = (fight.before, fight.after)
                ending = "It worked out" if fight.winner is side else "It cost them"
                score = f"{fight.kills[side]}-{fight.kills[side.opponent]} in kills"
                yield game.finding(
                    side,
                    Verdict.QUESTIONABLE,
                    span,
                    f"Fought {ours}v{theirs} near {presence.place}",
                    f"The minimap showed {ours} of them against {theirs}. {ending}: {score}.",
                    "Back off or stall until teammates arrive, or take something on the other "
                    "side of the map while the enemy is grouped.",
                )
                yield game.finding(
                    side.opponent,
                    Verdict.GOOD,
                    span,
                    f"Fought {theirs}v{ours} near {presence.place}",
                    f"They brought {theirs} against {ours} before committing.",
                    "Keep looking for these fights: the numbers were on their side.",
                )


class ConversionRule:
    """Kills only matter if they lead to something permanent."""

    window_seconds = 90

    def review(self, game: Game) -> Iterator[Finding]:
        for fight in game.fights:
            side = fight.winner
            if side is None or fight.margin(side) < CLEAR_WIN:
                continue
            deadline = fight.after.clock + self.window_seconds
            taken = game.objectives(side, fight.before.clock, deadline)
            score = f"{fight.kills[side]}-{fight.kills[side.opponent]}"
            span = (fight.before, fight.after)
            if taken:
                yield game.finding(
                    side,
                    Verdict.GOOD,
                    span,
                    f"Turned a {score} fight into {_list(taken)}",
                    f"They took {_list(taken)} within {self.window_seconds} seconds of winning.",
                    "This is how leads grow. Agree on the next target before the fight ends.",
                )
            elif game.timeline[-1].clock >= deadline:
                yield game.finding(
                    side,
                    Verdict.QUESTIONABLE,
                    span,
                    f"Won a {score} fight but took nothing",
                    f"No tower or dragon followed in the next {self.window_seconds} seconds.",
                    "While enemies are dead, push the nearest wave into a tower or start an "
                    "objective before resetting.",
                )


class FightFromBehindRule:
    """An even fight favours the richer team."""

    large_deficit = 3000

    def review(self, game: Game) -> Iterator[Finding]:
        for fight in game.fights:
            winner = fight.winner
            if winner is None or fight.margin(winner) < CLEAR_WIN:
                continue
            side = winner.opponent
            deficit = fight.before.side(winner).gold - fight.before.side(side).gold
            if deficit >= self.large_deficit:
                yield game.finding(
                    side,
                    Verdict.QUESTIONABLE,
                    (fight.before, fight.after),
                    f"Lost a fight while {deficit / 1000:.1f}k gold behind",
                    f"The enemy had more items, and won {fight.kills[winner]}-{fight.kills[side]}.",
                    "This far behind, avoid open fights. Defend, trade side lanes, and wait for "
                    "someone to be caught out of position.",
                )


class LostLeadRule:
    """Finds the stretches where a winning position slipped away."""

    window_seconds = 180
    comfortable = 0.65
    large_drop = 0.15

    def review(self, game: Game) -> Iterator[Finding]:
        for side in Side:
            busy_until = -1
            for index, before in enumerate(game.timeline):
                chance = game.win.of(side, before)
                if before.clock <= busy_until or chance < self.comfortable:
                    continue
                window = [
                    later
                    for later in game.timeline[index + 1 :]
                    if later.clock <= before.clock + self.window_seconds
                ]
                after = min(window, key=lambda later: game.win.of(side, later), default=before)
                if chance - game.win.of(side, after) < self.large_drop:
                    continue
                busy_until = after.clock
                yield game.finding(
                    side,
                    Verdict.QUESTIONABLE,
                    (before, after),
                    f"Let a {chance:.0%} position slip to {game.win.of(side, after):.0%}",
                    f"In {after.clock - before.clock} seconds the enemy gained "
                    f"{_gains(before, after, side.opponent)}.",
                    "With a lead, make the enemy come to you: hold vision, keep waves pushed, "
                    "and only fight on your terms.",
                )


class TradeRule:
    """Giving something up is fine if you take something back."""

    window_seconds = 45

    def review(self, game: Game) -> Iterator[Finding]:
        for side in Side:
            busy_until = -1
            for event in game.events:
                if event.kind not in OBJECTIVES or event.side is side or event.clock <= busy_until:
                    continue
                start, end = event.clock - self.window_seconds, event.clock + self.window_seconds
                answer = game.objectives(side, max(start, busy_until + 1), end)
                if not answer:
                    continue
                busy_until = max(event.clock, *(taken.clock for taken in answer))
                yield game.finding(
                    side,
                    Verdict.GOOD,
                    (event.before, event.after),
                    f"Traded {_list([event])} for {_list(answer)}",
                    f"They answered the enemy's {event.kind} within {self.window_seconds} seconds.",
                    "Good map awareness: when one side of the map is lost, take the other.",
                )


RULES: tuple[Rule, ...] = (
    NumbersRule(),
    ConversionRule(),
    FightFromBehindRule(),
    LostLeadRule(),
    TradeRule(),
)


def review_game(game: Game, rules: Iterable[Rule] = RULES) -> tuple[Finding, ...]:
    findings = [finding for rule in rules for finding in rule.review(game)]
    return tuple(sorted(findings, key=lambda finding: finding.clock))


def _list(events: Sequence[Event]) -> str:
    """'2 towers and 1 dragon'"""
    totals = {
        kind: sum(event.count for event in events if event.kind is kind) for kind in OBJECTIVES
    }
    parts = [f"{n} {kind}{'s' if n > 1 else ''}" for kind, n in totals.items() if n]
    return " and ".join(parts)


def _gains(before: Snapshot, after: Snapshot, side: Side) -> str:
    start, end = before.side(side), after.side(side)
    gained = {
        "kill": end.kills - start.kills,
        "tower": end.towers - start.towers,
        "dragon": end.dragons - start.dragons,
    }
    parts = [f"{n} {name}{'s' if n > 1 else ''}" for name, n in gained.items() if n]
    lead = abs(after.gold_lead - before.gold_lead) / 1000
    return ", ".join([*parts, f"{lead:.1f}k gold on them"])
