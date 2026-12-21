"""Everything there is to say about one game, wherever it came from."""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field

from league_analyst.application.train import Knowledge
from league_analyst.domain.draft import Draft, Side
from league_analyst.domain.draft_report import DraftReport, evaluate_draft
from league_analyst.domain.engagement import FightJudge
from league_analyst.domain.events import Event, EventKind
from league_analyst.domain.fight_check import FightCheck, check_fights
from league_analyst.domain.fights import FIGHT_RADIUS
from league_analyst.domain.minimap import describe_place
from league_analyst.domain.players import Death, PlayerReport, PlayerResult, advise
from league_analyst.domain.review import Finding, Game, review_game
from league_analyst.domain.timeline import Snapshot
from league_analyst.domain.turning_points import Breakdown, Moment, break_down, find_moments
from league_analyst.domain.vod import Vod
from league_analyst.domain.win_probability import WinProbability


@dataclass(frozen=True)
class Recording:
    """What a reader found out about a game."""

    draft: Draft
    timeline: tuple[Snapshot, ...] = ()
    events: tuple[Event, ...] | None = None
    """None if they have to be worked out from the timeline."""
    results: tuple[PlayerResult, ...] = ()
    bans: Mapping[Side, tuple[str, ...]] = field(default_factory=dict)
    video: str | None = None
    """A video file on this computer."""
    vod: Vod | None = None
    """An official broadcast."""
    note: str | None = None
    """Why something is missing, for the person reading the report."""


@dataclass(frozen=True)
class LogEntry:
    clock: int
    kind: EventKind
    side: Side
    count: int
    killer: str | None
    victim: str | None
    assists: tuple[str, ...]
    x: float | None
    y: float | None


REPORT_FORMAT = 2
"""Goes up when reviews learn something new, so that older ones are made again."""


@dataclass(frozen=True)
class GameReport:
    video: str | None
    vod: Vod | None
    note: str | None
    winner: Side | None
    draft: DraftReport
    bans: Mapping[Side, tuple[str, ...]]
    players: tuple[PlayerReport, ...]
    timeline: tuple[Snapshot, ...]
    blue_win_probability: tuple[float, ...]
    """One value for each snapshot of the timeline."""
    log: tuple[LogEntry, ...]
    moments: tuple[Moment, ...]
    breakdown: Breakdown | None
    findings: tuple[Finding, ...]
    fights: tuple[FightCheck, ...] = ()
    """Empty until the app has learned about fights."""
    format: int = 1


def build_report(
    recording: Recording, knowledge: Knowledge, fights: FightJudge | None = None
) -> GameReport:
    win = WinProbability(knowledge.win_model)
    timeline = recording.timeline
    game = Game.from_timeline(timeline, win, recording.events)
    moments = find_moments(timeline, game.events, win) if timeline else ()
    return GameReport(
        video=recording.video,
        vod=recording.vod,
        note=recording.note,
        winner=next((p.side for p in recording.results if p.won), None),
        draft=evaluate_draft(recording.draft, knowledge.history, knowledge.draft_model),
        bans=recording.bans,
        players=tuple(_report_player(p, game, knowledge) for p in recording.results),
        timeline=timeline,
        blue_win_probability=tuple(win.of(Side.BLUE, snapshot) for snapshot in timeline),
        log=tuple(
            LogEntry(e.clock, e.kind, e.side, e.count, e.killer, e.victim, e.assists, e.x, e.y)
            for e in game.events
        ),
        moments=moments,
        breakdown=break_down(timeline, moments, win) if timeline else None,
        findings=review_game(game),
        fights=check_fights(timeline, game.events, fights) if fights else (),
        format=REPORT_FORMAT,
    )


def _report_player(player: PlayerResult, game: Game, knowledge: Knowledge) -> PlayerReport:
    comparisons = knowledge.benchmarks.compare(player)
    if not game.timeline:
        return PlayerReport(player, comparisons, advice=advise(player.role, comparisons, ()))
    kills = [event for event in game.events if event.kind is EventKind.KILL]
    deaths = sorted(
        (_death(e, player, game.win) for e in kills if e.victim == player.champion),
        key=lambda death: death.cost,
        reverse=True,
    )
    gained = sum(
        _worth(e, game.win) / (1 + len(e.assists))
        for e in kills
        if player.champion in (e.killer, *e.assists)
    )
    return PlayerReport(
        player,
        comparisons,
        deaths=tuple(deaths),
        impact=gained - sum(death.cost for death in deaths),
        advice=advise(player.role, comparisons, deaths),
    )


def _worth(kill: Event, win: WinProbability) -> float:
    """How much the gold from one kill moved the win chance of the team that got it."""
    lead = kill.before.gold_lead
    gained = kill.gold if kill.side is Side.BLUE else -kill.gold
    return win.with_lead(kill.side, kill.clock, lead + gained) - win.with_lead(
        kill.side, kill.clock, lead
    )


def _death(kill: Event, player: PlayerResult, win: WinProbability) -> Death:
    x, y = (kill.x, kill.y) if kill.x is not None and kill.y is not None else (0.5, 0.5)
    return Death(
        clock=kill.clock,
        video_second=kill.before.video_second,
        place=describe_place(x, y),
        alone=_nobody_near(kill.before, player, x, y),
        cost=_worth(kill, win),
    )


def _nobody_near(moment: Snapshot, player: PlayerResult, x: float, y: float) -> bool:
    teammates: Sequence[float] = [
        position.distance_to(x, y)
        for position in moment.positions
        if position.side is player.side and position.champion != player.champion
    ]
    return all(distance > FIGHT_RADIUS for distance in teammates)
