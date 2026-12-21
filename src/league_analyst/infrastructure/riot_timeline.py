"""Turns Riot's match timeline into the project's own timeline.

Riot reports gold and positions once a minute, and kills and objectives to the millisecond. In
between, gold grows evenly except for kill gold, which lands at the kill, and positions move in a
straight line between known points, including every kill.
"""

from bisect import bisect_right
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field, replace
from itertools import pairwise
from typing import Any

from league_analyst.domain.draft import Side
from league_analyst.domain.events import Event, EventKind
from league_analyst.domain.minimap import Position
from league_analyst.domain.timeline import PlayerState, Snapshot, TeamState
from league_analyst.domain.vod import Pause

type Json = dict[str, Any]

MAP_WIDTH, MAP_HEIGHT = 14820, 14881
STEP_SECONDS = 5
MONSTERS = {
    "DRAGON": EventKind.DRAGON,
    "BARON_NASHOR": EventKind.BARON,
    "RIFTHERALD": EventKind.HERALD,
    "HORDE": EventKind.GRUB,
}
BUILDINGS = {
    "TOWER_BUILDING": EventKind.TOWER,
    "INHIBITOR_BUILDING": EventKind.INHIBITOR,
}
# Seconds until a champion returns, by level. Late in the game it takes up to half as long again.
RESPAWN = (10, 10, 12, 12, 14, 16, 20, 25, 28, 32, 35, 37, 40, 42, 45, 47, 50, 52)


@dataclass(frozen=True)
class RawEvent:
    second: float
    kind: EventKind
    side: Side
    killer: int
    victim: int
    assists: tuple[int, ...]
    gold: int
    place: tuple[float, float] | None


@dataclass
class Track:
    """Everything known about one player."""

    champion: str
    side: Side
    seconds: list[float] = field(default_factory=list)
    gold: list[int] = field(default_factory=list)
    cs: list[int] = field(default_factory=list)
    levels: list[int] = field(default_factory=list)
    health: list[float] = field(default_factory=list)
    places: dict[float, tuple[float, float]] = field(default_factory=dict)
    bags: list[tuple[float, tuple[int, ...]]] = field(default_factory=list)
    """What they carried, from each second on which that changed."""
    earned: list[tuple[float, int]] = field(default_factory=list)
    """Gold from kills, at the second it arrived."""
    kills: list[float] = field(default_factory=list)
    deaths: list[float] = field(default_factory=list)
    assists: list[float] = field(default_factory=list)

    def gold_at(self, second: float) -> int:
        index, share = _between(self.seconds, second)
        start, end = self.gold[index], self.gold[min(index + 1, len(self.gold) - 1)]
        since = self.seconds[index]
        until = self.seconds[min(index + 1, len(self.seconds) - 1)]
        sudden = [(at, gold) for at, gold in self.earned if since < at <= until]
        steady = max(0, end - start - sum(gold for _, gold in sudden))
        landed = sum(gold for at, gold in sudden if at <= second)
        return min(end, round(start + steady * share + landed))

    def state(self, second: float) -> PlayerState:
        index, _ = _between(self.seconds, second)
        return PlayerState(
            champion=self.champion,
            side=self.side,
            level=self.levels[index],
            gold=self.gold_at(second),
            cs=self.cs[index],
            kills=bisect_right(self.kills, second),
            deaths=bisect_right(self.deaths, second),
            assists=bisect_right(self.assists, second),
            alive=not self._is_dead(second),
            health=self.health[index],
            items=self.items_at(second),
        )

    def items_at(self, second: float) -> tuple[int, ...]:
        index = bisect_right(self.bags, second, key=lambda bag: bag[0])
        return self.bags[index - 1][1] if index else ()

    def position(self, second: float) -> Position | None:
        if self._is_dead(second) or not self.places:
            return None
        known = sorted(self.places)
        index, share = _between(known, second)
        x1, y1 = self.places[known[index]]
        x2, y2 = self.places[known[min(index + 1, len(known) - 1)]]
        return Position(self.champion, self.side, x1 + (x2 - x1) * share, y1 + (y2 - y1) * share)

    def _is_dead(self, second: float) -> bool:
        index = bisect_right(self.deaths, second) - 1
        if index < 0:
            return False
        level = self.levels[_between(self.seconds, self.deaths[index])[0]]
        return second < self.deaths[index] + RESPAWN[min(level, len(RESPAWN)) - 1]


def read_timeline(
    match: Json,
    timeline: Json,
    display_name: Callable[[str], str | None],
    video_second: Callable[[float], float] = float,
) -> tuple[tuple[Snapshot, ...], tuple[Event, ...]]:
    """`video_second` says where in a broadcast each second of the game is."""
    tracks = {
        int(player["participantId"]): Track(
            display_name(player["championName"]) or player["championName"],
            Side.BLUE if player["teamId"] == 100 else Side.RED,
        )
        for player in match["info"]["participants"]
    }
    frames = timeline["info"]["frames"]
    for frame in frames:
        second = frame["timestamp"] / 1000
        for number, track in tracks.items():
            state = frame["participantFrames"][str(number)]
            track.seconds.append(second)
            track.gold.append(state["totalGold"])
            track.cs.append(state["minionsKilled"] + state["jungleMinionsKilled"])
            track.levels.append(state["level"])
            track.health.append(health_of(state))
            if "position" in state:
                track.places[second] = place_on_map(state["position"])
    events = [
        event for frame in frames for raw in frame["events"] if (event := _event(raw, tracks))
    ]
    for event in events:
        _note(event, tracks)
    _fill_bags(frames, tracks)
    end = tracks[1].seconds[-1]
    readings = set(tracks[1].seconds)
    seconds = sorted(
        {*range(0, int(end) + 1, STEP_SECONDS), *(e.second for e in events), *readings}
    )
    snapshots = {
        s: replace(_snapshot(s, tracks, events, video_second(s)), is_reading=s in readings)
        for s in seconds
    }
    return tuple(snapshots.values()), tuple(_finish(e, tracks, seconds, snapshots) for e in events)


def read_pauses(timeline: Json) -> tuple[Pause, ...]:
    """Compares real time with game time after each pause. The first entry is the game starting."""
    ends = [
        event
        for frame in timeline["info"]["frames"]
        for event in frame["events"]
        if event["type"] == "PAUSE_END" and "realTimestamp" in event
    ]
    pauses = []
    for before, after in pairwise(ends):
        real = after["realTimestamp"] - before["realTimestamp"]
        lost = (real - (after["timestamp"] - before["timestamp"])) / 1000
        if lost >= 1:
            pauses.append(Pause(after["timestamp"] / 1000, lost))
    return tuple(pauses)


def _event(raw: Json, tracks: dict[int, Track]) -> RawEvent | None:
    killer = int(raw.get("killerId") or 0)
    gold = int(raw.get("bounty") or 0) + int(raw.get("shutdownBounty") or 0)
    if raw["type"] == "CHAMPION_KILL":
        kind, victim = EventKind.KILL, int(raw["victimId"])
        side = tracks[victim].side.opponent
    elif raw["type"] == "BUILDING_KILL" and raw["buildingType"] in BUILDINGS:
        kind, victim = BUILDINGS[raw["buildingType"]], 0
        # The team in this event is the one that lost the building.
        side = Side.RED if raw["teamId"] == 100 else Side.BLUE
    elif raw["type"] == "ELITE_MONSTER_KILL" and raw["monsterType"] in MONSTERS:
        kind, victim = MONSTERS[raw["monsterType"]], 0
        side = Side.BLUE if raw["killerTeamId"] == 100 else Side.RED
    else:
        return None
    return RawEvent(
        second=raw["timestamp"] / 1000,
        kind=kind,
        side=side,
        killer=killer,
        victim=victim,
        assists=tuple(raw.get("assistingParticipantIds") or ()),
        gold=gold,
        place=place_on_map(raw["position"]) if "position" in raw else None,
    )


def _fill_bags(frames: Sequence[Json], tracks: dict[int, Track]) -> None:
    bags: dict[int, list[int]] = {number: [] for number in tracks}
    for event in (event for frame in frames for event in frame["events"]):
        bag = bags.get(event.get("participantId", 0))
        if bag is None:
            continue
        gained, lost = {
            "ITEM_PURCHASED": (event.get("itemId"), None),
            "ITEM_DESTROYED": (None, event.get("itemId")),
            "ITEM_SOLD": (None, event.get("itemId")),
            "ITEM_UNDO": (event.get("afterId"), event.get("beforeId")),
        }.get(event["type"], (None, None))
        if lost in bag:
            bag.remove(lost)
        if gained:
            bag.append(gained)
        if gained or lost:
            tracks[event["participantId"]].bags.append((event["timestamp"] / 1000, tuple(bag)))


def _note(event: RawEvent, tracks: dict[int, Track]) -> None:
    """Writes a kill into the records of everyone involved."""
    if event.kind is not EventKind.KILL:
        return
    if event.killer in tracks:
        tracks[event.killer].kills.append(event.second)
        tracks[event.killer].earned.append((event.second, event.gold))
    tracks[event.victim].deaths.append(event.second)
    for helper in event.assists:
        tracks[helper].assists.append(event.second)
    if event.place:
        # Whoever got the kill was near it, though long-range champions can be further away.
        for number in (event.killer, event.victim, *event.assists):
            if number in tracks:
                tracks[number].places[event.second] = event.place


def _snapshot(
    second: float, tracks: dict[int, Track], events: Iterable[RawEvent], video_second: float
) -> Snapshot:
    players = tuple(track.state(second) for track in tracks.values())
    done = [event for event in events if event.second <= second]

    def team(side: Side) -> TeamState:
        def count(kind: EventKind) -> int:
            return sum(event.kind is kind and event.side is side for event in done)

        return TeamState(
            gold=sum(player.gold for player in players if player.side is side),
            kills=count(EventKind.KILL),
            towers=count(EventKind.TOWER),
            dragons=count(EventKind.DRAGON),
            barons=count(EventKind.BARON),
        )

    places = (track.position(second) for track in tracks.values())
    return Snapshot(
        video_second=video_second,
        clock=int(second),
        blue=team(Side.BLUE),
        red=team(Side.RED),
        positions=tuple(place for place in places if place),
        players=players,
    )


def _finish(
    event: RawEvent,
    tracks: dict[int, Track],
    seconds: Sequence[float],
    snapshots: dict[float, Snapshot],
) -> Event:
    def name(number: int) -> str | None:
        return tracks[number].champion if number in tracks else None

    index = seconds.index(event.second)
    return Event(
        kind=event.kind,
        side=event.side,
        count=1,
        before=snapshots[seconds[max(0, index - 1)]],
        after=snapshots[event.second],
        killer=name(event.killer),
        victim=name(event.victim),
        assists=tuple(tracks[number].champion for number in event.assists if number in tracks),
        gold=event.gold,
        x=event.place[0] if event.place else None,
        y=event.place[1] if event.place else None,
    )


def health_of(state: Json) -> float:
    numbers = state.get("championStats", {})
    return numbers["health"] / numbers["healthMax"] if numbers.get("healthMax") else 1.0


def place_on_map(position: Json) -> tuple[float, float]:
    """Riot counts from the bottom left corner, and this project from the top left."""
    return position["x"] / MAP_WIDTH, 1 - position["y"] / MAP_HEIGHT


def _between(known: Sequence[float], second: float) -> tuple[int, float]:
    """The last known point at or before this second, and how far it is to the next one."""
    index = max(0, bisect_right(known, second) - 1)
    if index + 1 >= len(known):
        return index, 0.0
    start, end = known[index], known[index + 1]
    return index, min(1.0, max(0.0, (second - start) / (end - start)))
