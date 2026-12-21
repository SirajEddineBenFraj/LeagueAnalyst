"""Studies one lane matchup across several games: who leads when, and what the winners did."""

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import pairwise
from statistics import mean, pstdev

from league_analyst.domain.draft import Role, Side
from league_analyst.domain.pro_games import LaneLead

LANE_MINUTES = 15
KEY_LEVELS = (2, 3, 6, 11)
WINDOW = 3
"""Minutes. Long enough for a trade, a wave and a reset."""
CLEAR_SWING = 100
"""Gold. About five minions, so smaller swings are noise."""
EVEN_WITHIN = 200
"""Gold. With a larger possible error, "even" would only mean "too few games to tell"."""
FEWEST_GAMES = 5
FEWEST_IN_BAND = 15
USUALLY = 0.75
"""The share of games that must agree before something counts as a pattern."""
SHORTEST_WINDOW = 4
"""Seconds. Less than this is too short to act on."""
LEAD_BANDS = (-1000, -300, 300, 1000)


@dataclass(frozen=True)
class LaneMinute:
    """Leads are mine minus theirs."""

    minute: int
    gold: int
    cs: int
    xp: int
    my_level: int
    their_level: int
    my_health: float
    their_health: float


@dataclass(frozen=True)
class Buy:
    clock: int
    item: int


@dataclass(frozen=True)
class LaneKill:
    """A death of one of the two laners."""

    clock: int
    mine: bool
    """True if they died, and False if I did."""
    alone: bool
    """The other laner did it without help."""
    killers: tuple[str, ...]
    my_level: int
    their_level: int


@dataclass(frozen=True)
class Laner:
    champion: str
    player: str
    levels: dict[int, int]
    """The second each level was reached."""
    first_reset: int | None
    items: tuple[Buy, ...]
    """Finished items, in order."""


@dataclass(frozen=True)
class LaneGame:
    role: Role
    side: Side
    won: bool
    me: Laner
    them: Laner
    minutes: tuple[LaneMinute, ...]
    kills: tuple[LaneKill, ...]


@dataclass(frozen=True)
class Breakpoint:
    """A moment that shifts the matchup, averaged over the games."""

    name: str
    mine: float
    theirs: float
    """Seconds into the game."""
    games: int
    first: tuple[int, int]
    """In how many of the games I got there first, and in how many they did."""

    @property
    def leader_is_me(self) -> bool | None:
        """None when neither usually gets there first."""
        if self.games < FEWEST_GAMES or max(self.first) / self.games < USUALLY:
            return None
        return self.first[0] > self.first[1]


@dataclass(frozen=True)
class Stretch:
    """A few minutes in which one of the two usually gains gold."""

    start: int
    end: int
    gold: float


@dataclass(frozen=True)
class Study:
    """What the watched games have in common."""

    games: int
    won: int
    gold_by_minute: tuple[float, ...]
    breakpoints: tuple[Breakpoint, ...]
    stretches: tuple[Stretch, ...]
    solo_kills: tuple[int, int]
    """Mine, then theirs."""


@dataclass(frozen=True)
class LeadBand:
    """How often games are won from one range of leads at 15 minutes."""

    low: int | None
    high: int | None
    games: int
    won: int


@dataclass(frozen=True)
class Numbers:
    """Every professional game of a matchup."""

    games: int
    won: int
    timed: int
    """Games with numbers for the early game."""
    gold: tuple[float, float] | None
    cs: tuple[float, float] | None
    xp: tuple[float, float] | None
    """My average lead at 10 and at 15 minutes."""
    gold_error: float
    """The average lead at 15 minutes could be off by this much, through luck alone."""
    bands: tuple[LeadBand, ...]


def count_up(games: Sequence[tuple[bool, LaneLead | None]]) -> Numbers:
    """Takes who won and my lead, for every game."""
    leads = [(won, lead) for won, lead in games if lead]

    def average(ask: Callable[[LaneLead], tuple[int, int]]) -> tuple[float, float] | None:
        pairs = [ask(lead) for _, lead in leads]
        return (mean(p[0] for p in pairs), mean(p[1] for p in pairs)) if pairs else None

    bands = []
    for low, high in pairwise((None, *LEAD_BANDS, None)):
        inside = [
            won
            for won, lead in leads
            if (low is None or lead.gold[1] >= low) and (high is None or lead.gold[1] < high)
        ]
        bands.append(LeadBand(low, high, len(inside), sum(inside)))
    spread = pstdev([lead.gold[1] for _, lead in leads]) if leads else 0.0
    return Numbers(
        games=len(games),
        won=sum(won for won, _ in games),
        timed=len(leads),
        gold=average(lambda lead: lead.gold),
        cs=average(lambda lead: lead.cs),
        xp=average(lambda lead: lead.xp),
        gold_error=1.96 * spread / math.sqrt(len(leads)) if leads else 0.0,
        bands=tuple(bands) if leads else (),
    )


def study(games: Sequence[LaneGame]) -> Study:
    shortest = min((len(game.minutes) for game in games), default=0)
    alone = [kill.mine for game in games for kill in game.kills if kill.alone]
    return Study(
        games=len(games),
        won=sum(game.won for game in games),
        gold_by_minute=tuple(
            mean(game.minutes[minute].gold for game in games) for minute in range(shortest)
        ),
        breakpoints=tuple(_breakpoints(games)),
        stretches=tuple(_stretches(games, shortest)),
        solo_kills=(sum(alone), len(alone) - sum(alone)),
    )


def _breakpoints(games: Sequence[LaneGame]) -> list[Breakpoint]:
    def first_item(laner: Laner) -> int | None:
        return laner.items[0].clock if laner.items else None

    questions: list[tuple[str, Callable[[Laner], int | None]]] = [
        *((f"Level {n}", lambda laner, n=n: laner.levels.get(n)) for n in KEY_LEVELS),
        ("First reset", lambda laner: laner.first_reset),
        ("First item", first_item),
    ]
    found = []
    for name, ask in questions:
        # Only games where both got there, so the two averages can be compared.
        pairs = [(ask(game.me), ask(game.them)) for game in games]
        both = [(mine, theirs) for mine, theirs in pairs if mine is not None and theirs is not None]
        if both:
            mine, theirs = (mean(column) for column in zip(*both, strict=True))
            first = sum(a < b for a, b in both), sum(a > b for a, b in both)
            found.append(Breakpoint(name, mine, theirs, len(both), first))
    return sorted(found, key=lambda point: point.mine)


def _stretches(games: Sequence[LaneGame], minutes: int) -> list[Stretch]:
    """The best and the worst few minutes, if most games agree on them."""
    if len(games) < FEWEST_GAMES:
        return []
    found = []
    for start in range(minutes - WINDOW):
        gains = [game.minutes[start + WINDOW].gold - game.minutes[start].gold for game in games]
        average = mean(gains)
        agree = sum((gain > 0) == (average > 0) for gain in gains) / len(gains)
        if abs(average) >= CLEAR_SWING and agree >= USUALLY:
            found.append(Stretch(start, start + WINDOW, average))
    best = max(found, key=lambda s: s.gold, default=None)
    worst = min(found, key=lambda s: s.gold, default=None)
    return [s for s, wanted in ((best, 1), (worst, -1)) if s and s.gold * wanted > 0]


def lessons(numbers: Numbers, watched: Study, me: str, them: str) -> tuple[str, ...]:
    """Says in words what the numbers mean for the person playing `me`."""
    return (*_from_numbers(numbers, me), *_from_study(watched, me, them))


def _from_numbers(numbers: Numbers, me: str) -> list[str]:
    if numbers.timed < FEWEST_GAMES or not numbers.gold or not numbers.cs:
        return []
    found = []
    lead, cs = numbers.gold[1], numbers.cs[1]
    if abs(lead) > numbers.gold_error:
        found.append(
            f"{me} is usually {abs(lead):.0f} gold and {abs(cs):.0f} CS "
            f"{'ahead' if lead > 0 else 'behind'} at 15 minutes."
            if (cs > 0) == (lead > 0)
            else f"{me} is usually {abs(lead):.0f} gold {'ahead' if lead > 0 else 'behind'} at "
            f"15 minutes, which comes from kills and plates and not from CS."
        )
    elif numbers.gold_error < EVEN_WITHIN:
        found.append("Neither side usually comes out ahead, so execution decides this matchup.")
    behind, ahead = numbers.bands[0], numbers.bands[-1]
    if behind.games >= FEWEST_IN_BAND:
        found.append(
            f"From {-LEAD_BANDS[0]} gold behind at 15 minutes, "
            f"{behind.won / behind.games:.0%} of games are still won."
        )
    if ahead.games >= FEWEST_IN_BAND:
        found.append(
            f"A lead of {LEAD_BANDS[-1]} gold at 15 minutes wins {ahead.won / ahead.games:.0%} "
            f"of games."
        )
    return found


def _from_study(watched: Study, me: str, them: str) -> list[str]:
    found = []
    for stretch in watched.stretches:
        found.append(
            f"Minutes {stretch.start} to {stretch.end} favour {me if stretch.gold > 0 else them}, "
            f"by {abs(stretch.gold):.0f} gold on average."
        )
    for point in watched.breakpoints:
        ahead = point.leader_is_me
        # Later resets are not better or worse by themselves, so they get no advice.
        if ahead is None or point.name == "First reset" or point.mine > LANE_MINUTES * 60:
            continue
        start, end = sorted((point.mine, point.theirs))
        if end - start < SHORTEST_WINDOW:
            continue
        found.append(
            f"{point.name}: you usually get there first, at {clock(start)} against {clock(end)}. "
            f"Fight in between."
            if ahead
            else f"{point.name}: {them} usually gets there first, at {clock(start)} against "
            f"{clock(end)}. Give space until then."
        )
    mine, theirs = watched.solo_kills
    if mine + theirs >= 2:
        found.append(f"Solo kills in the watched lanes: {mine} for {me}, {theirs} for {them}.")
    return found


def clock(seconds: float) -> str:
    return f"{int(seconds) // 60}:{int(seconds) % 60:02}"
