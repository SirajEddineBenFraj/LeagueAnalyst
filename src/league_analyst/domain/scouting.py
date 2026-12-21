"""Reads a team's habits from its latest games: what to ban, where to push, when to be careful."""

import math
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum
from statistics import mean

from league_analyst.domain.draft import Role, Side
from league_analyst.domain.events import join
from league_analyst.domain.pro_games import ProGame

GAMES_STUDIED = 40
PLAYER_WINDOW = timedelta(days=150)
FEWEST_GAMES = 8
SETTLED_LEAD = 1000
"""Gold at 15 minutes. Most games with such a lead are won."""
MOST_TARGETS = 6
STEADYING_GAMES = 10
OBJECTIVES = ("dragon", "herald", "tower", "baron")

type Played = tuple[ProGame, Side]


class Tone(StrEnum):
    WEAKNESS = "weakness"
    STRENGTH = "strength"
    HABIT = "habit"


@dataclass(frozen=True)
class Record:
    games: int
    won: int

    @property
    def rate(self) -> float:
        return self.won / self.games if self.games else 0.0


@dataclass(frozen=True)
class Pick:
    champion: str
    games: int
    won: int
    last_played: datetime


@dataclass(frozen=True)
class PlayerScout:
    name: str
    role: Role
    games: int
    pool: tuple[Pick, ...]
    """The most played first."""
    gold_at_15: float | None
    """Against their lane opponent, on average."""


@dataclass(frozen=True)
class Target:
    """A champion worth banning, because one player leans on it."""

    champion: str
    player: str
    role: Role
    games: int
    won: int
    share: float
    """Of this player's games."""


@dataclass(frozen=True)
class Insight:
    tone: Tone
    text: str


@dataclass(frozen=True)
class TeamScout:
    team: str
    since: datetime
    until: datetime
    record: Record
    sides: Mapping[Side, Record]
    form: tuple[bool, ...]
    """The latest results, newest first."""
    bans: tuple[tuple[str, int], ...]
    banned_against: tuple[tuple[str, int], ...]
    first_picks: tuple[tuple[str, int], ...]
    """What they take with their very first pick."""
    firsts: Mapping[str, float]
    """How often they are first to each objective. Half is average, by definition."""
    gold_at_15: float | None
    ahead: Record
    behind: Record
    players: tuple[PlayerScout, ...]
    targets: tuple[Target, ...]
    insights: tuple[Insight, ...]
    game_ids: tuple[str, ...]
    """Newest first."""


def scout(team: str, games: Sequence[ProGame]) -> TeamScout | None:
    """None for a team nobody has data on."""
    everything = [(g, side) for g in games for side in Side if g.draft.side(side).team == team]
    everything.sort(key=lambda played: played[0].played_at, reverse=True)
    played = everything[:GAMES_STUDIED]
    if not played:
        return None
    newest, side = played[0]
    lineup = newest.draft.side(side).players
    since = newest.played_at - PLAYER_WINDOW
    players = tuple(_player(name, role, since, games) for role, name in lineup.items())
    leads = [(game.winner is side, lead) for game, side in played if (lead := _lead(game, side))]
    ahead = [won for won, lead in leads if lead >= SETTLED_LEAD]
    behind = [won for won, lead in leads if lead <= -SETTLED_LEAD]
    found = TeamScout(
        team=team,
        since=played[-1][0].played_at,
        until=newest.played_at,
        record=_record(game.winner is side for game, side in played),
        sides={s: _record(game.winner is s for game, side in played if side is s) for s in Side},
        form=tuple(game.winner is side for game, side in played[:10]),
        bans=_count(ban for game, side in played for ban in game.bans[side]),
        banned_against=_count(ban for game, side in played for ban in game.bans[side.opponent]),
        first_picks=_count(
            game.pick_order[side][0] for game, side in played if game.pick_order.get(side)
        ),
        firsts={
            name: mean(game.firsts[name] is side for game, side in known)
            for name in OBJECTIVES
            if (known := [entry for entry in played if name in entry[0].firsts])
        },
        gold_at_15=mean(lead for _, lead in leads) if leads else None,
        ahead=_record(ahead),
        behind=_record(behind),
        players=players,
        targets=_targets(players),
        insights=(),
        game_ids=tuple(game.game_id for game, _ in played),
    )
    recent = [game for game in games if game.played_at >= found.since]
    order = {Tone.WEAKNESS: 0, Tone.STRENGTH: 1, Tone.HABIT: 2}
    insights = [
        *_insights(found, usual_with_a_lead(games)),
        *_ban_habits(found, _ban_shares(recent)),
    ]
    return replace(found, insights=tuple(sorted(insights, key=lambda i: order[i.tone])))


def usual_with_a_lead(games: Iterable[ProGame]) -> float:
    """How often professionals win from a clear lead at 15 minutes."""
    results = [
        (game.winner is Side.BLUE) == (lead > 0)
        for game in games
        if (lead := _lead(game, Side.BLUE)) and abs(lead) >= SETTLED_LEAD
    ]
    return mean(results) if results else 0.5


def _insights(found: TeamScout, usual: float) -> Iterable[Insight]:
    """Only what the number of games supports. Everything else stays a number on the page."""
    blue, red = found.sides[Side.BLUE], found.sides[Side.RED]
    fewest = min(blue.games, red.games)
    if fewest >= FEWEST_GAMES and abs(blue.rate - red.rate) > 1.2 * _error(fewest) * math.sqrt(2):
        good, bad = ("blue", "red") if blue.rate > red.rate else ("red", "blue")
        high, low = max(blue.rate, red.rate), min(blue.rate, red.rate)
        text = f"They win {high:.0%} on {good} side and {low:.0%} on {bad}. Send them to {bad}."
        yield Insight(Tone.WEAKNESS, text)
    if found.ahead.games >= FEWEST_GAMES and found.ahead.rate < usual - _error(found.ahead.games):
        yield Insight(
            Tone.WEAKNESS,
            f"They throw leads: {found.ahead.rate:.0%} won from {SETTLED_LEAD} gold ahead at 15 "
            f"minutes, against {usual:.0%} for most teams. Stay in the game.",
        )
    comeback = found.behind.rate - (1 - usual)
    if found.behind.games >= FEWEST_GAMES and comeback > _error(found.behind.games):
        yield Insight(
            Tone.STRENGTH,
            f"They come back: {found.behind.rate:.0%} won from {SETTLED_LEAD} gold behind at 15 "
            f"minutes, against {1 - usual:.0%} for most teams. Close games out.",
        )
    yield from _lane_insights(found)
    for name, share in found.firsts.items():
        if abs(share - 0.5) > _error(found.record.games):
            tone = Tone.STRENGTH if share > 0.5 else Tone.WEAKNESS
            what = "fight early for it" if share > 0.5 else "it is usually free for you"
            yield Insight(tone, f"They get the first {name} in {share:.0%} of games, so {what}.")
    for player in found.players:
        top = player.pool[:3]
        share = sum(pick.games for pick in top) / player.games if player.games else 0
        if player.games >= 2 * FEWEST_GAMES and len(top) == 3 and share >= 0.6:
            names = join([pick.champion for pick in top])
            yield Insight(
                Tone.WEAKNESS,
                f"{player.name} plays {names} in {share:.0%} of games. Banning two of them "
                f"changes the lane.",
            )


def _ban_habits(found: TeamScout, usual: Mapping[str, float]) -> Iterable[Insight]:
    """Everybody bans the strongest champions, so only a clear difference says something."""
    for counts, text in (
        (found.bans, "They ban {} in {:.0%} of drafts, and others in {:.0%}. They avoid it."),
        (found.banned_against, "{} is banned against them in {:.0%} of drafts, {:.0%} elsewhere."),
    ):
        for champion, count in counts[:5]:
            share = count / found.record.games
            if share - usual.get(champion, 0) > _error(found.record.games):
                yield Insight(Tone.HABIT, text.format(champion, share, usual.get(champion, 0)))


def _ban_shares(games: Sequence[ProGame]) -> dict[str, float]:
    """How often one team bans each champion."""
    counts = Counter(ban for game in games for bans in game.bans.values() for ban in bans)
    return {champion: count / (2 * len(games)) for champion, count in counts.items()}


def _lane_insights(found: TeamScout) -> Iterable[Insight]:
    lanes = [player for player in found.players if player.gold_at_15 is not None]
    if len(lanes) < len(Role) or min(player.games for player in lanes) < FEWEST_GAMES:
        return
    lanes.sort(key=lambda player: player.gold_at_15 or 0)
    weak, strong = lanes[0], lanes[-1]
    if (weak.gold_at_15 or 0) <= -100:
        text = (
            f"{weak.name} is {-(weak.gold_at_15 or 0):.0f} gold behind at 15 minutes on average. "
            f"The {weak.role} lane is where to play first."
        )
        yield Insight(Tone.WEAKNESS, text)
    if (strong.gold_at_15 or 0) >= 200:
        text = (
            f"{strong.name} is {strong.gold_at_15:.0f} gold ahead at 15 minutes on average. "
            f"Don't leave the {strong.role} lane alone."
        )
        yield Insight(Tone.STRENGTH, text)


def _player(name: str, role: Role, since: datetime, games: Iterable[ProGame]) -> PlayerScout:
    """Follows the person, so games on an earlier team count too."""
    played = [
        (game, side)
        for game in games
        if game.played_at >= since
        for side in Side
        if game.draft.side(side).players.get(role) == name
    ]
    pool: dict[str, list[Played]] = {}
    for game, side in played:
        pool.setdefault(game.draft.side(side).picks[role], []).append((game, side))
    leads = [
        lead.gold[1] if side is Side.BLUE else -lead.gold[1]
        for game, side in played
        if (lead := game.lanes.get(role))
    ]
    picks = [
        Pick(
            champion,
            len(entries),
            sum(game.winner is side for game, side in entries),
            max(game.played_at for game, _ in entries),
        )
        for champion, entries in pool.items()
    ]
    return PlayerScout(
        name,
        role,
        len(played),
        tuple(sorted(picks, key=lambda pick: (-pick.games, -pick.won))),
        mean(leads) if leads else None,
    )


def _targets(players: Iterable[PlayerScout]) -> tuple[Target, ...]:
    """Champions a player both plays a lot and wins with."""
    found = [
        Target(pick.champion, p.name, p.role, pick.games, pick.won, pick.games / p.games)
        for p in players
        for pick in p.pool
        if pick.games >= 3
    ]

    def worth(target: Target) -> float:
        steady = (target.won + STEADYING_GAMES / 2) / (target.games + STEADYING_GAMES)
        return target.share * steady

    return tuple(sorted(found, key=worth, reverse=True)[:MOST_TARGETS])


@dataclass(frozen=True)
class Risk:
    """One of my champions into one they play, which has clearly beaten it in professional games."""

    role: Role
    mine: str
    theirs: str
    player: str
    played: int
    record: Record


def find_risks(
    found: TeamScout,
    pools: Mapping[Role, Sequence[str]],
    table: Mapping[tuple[Role, str, str], Record],
) -> list[Risk]:
    """The champions they play most come first."""
    risks = [
        Risk(player.role, mine, pick.champion, player.name, pick.games, record)
        for player in found.players
        for mine in pools.get(player.role, ())
        for pick in player.pool
        if (record := table.get((player.role, mine, pick.champion)))
        and record.games >= FEWEST_GAMES
        and record.rate < 0.5 - _error(record.games)
    ]
    return sorted(risks, key=lambda risk: -risk.played)


def matchup_table(games: Iterable[ProGame]) -> dict[tuple[Role, str, str], Record]:
    """Every lane matchup, from the point of view of the champion named first."""
    results: Counter[tuple[Role, str, str]] = Counter()
    wins: Counter[tuple[Role, str, str]] = Counter()
    for game in games:
        for side in Side:
            theirs = game.draft.side(side.opponent).picks
            for role, champion in game.draft.side(side).picks.items():
                key = role, champion, theirs[role]
                results[key] += 1
                wins[key] += game.winner is side
    return {key: Record(count, wins[key]) for key, count in results.items()}


def _lead(game: ProGame, side: Side) -> int | None:
    """Gold at 15 minutes for this side, or None when a lane has no numbers."""
    if len(game.lanes) < len(Role):
        return None
    lead = sum(lane.gold[1] for lane in game.lanes.values())
    return lead if side is Side.BLUE else -lead


def _error(games: int) -> float:
    """How far a share can be off through luck, nine times out of ten."""
    return 1.64 * 0.5 / math.sqrt(games) if games else 1.0


def _record(results: Iterable[bool]) -> Record:
    found = list(results)
    return Record(len(found), sum(found))


def _count(names: Iterable[str]) -> tuple[tuple[str, int], ...]:
    return tuple(Counter(names).most_common(8))
