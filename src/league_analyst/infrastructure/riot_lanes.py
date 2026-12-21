"""Pulls single lanes and jungle clears out of Riot's match timelines."""

from collections.abc import Callable, Mapping
from dataclasses import replace
from typing import Any

from league_analyst.domain.draft import Role, Side
from league_analyst.domain.events import join
from league_analyst.domain.items import Item
from league_analyst.domain.jungle import (
    CS_PER_CAMP,
    WEAK_HEALTH,
    ClearStep,
    JungleGame,
    LanerState,
    Move,
    explain_gank,
    is_top_half,
    lane_at,
    nearest_camp,
)
from league_analyst.domain.matchup import LANE_MINUTES, Buy, LaneGame, LaneKill, LaneMinute, Laner
from league_analyst.domain.minimap import describe_place
from league_analyst.domain.pro_games import ProGame
from league_analyst.domain.vod import Pause
from league_analyst.infrastructure.riot_timeline import MONSTERS, place_on_map, read_pauses

type Json = dict[str, Any]

START_SHOPPING_SECONDS = 60
CLEAR_MINUTES = 5
MOVES_UNTIL_SECONDS = 12 * 60
FRESH_SECONDS = 30
"""How long health and position still say something about the present."""


class LaneReader:
    """Answers questions about one game."""

    def __init__(
        self,
        game: ProGame,
        match: Json,
        timeline: Json,
        display_name: Callable[[str], str | None],
        items: Mapping[int, Item],
    ) -> None:
        self._game = game
        self._items = items
        self._frames: list[Json] = timeline["info"]["frames"]
        self._pauses = read_pauses(timeline)
        self._events: list[Json] = [event for frame in self._frames for event in frame["events"]]
        names = {
            p["participantId"]: display_name(p["championName"]) or p["championName"]
            for p in match["info"]["participants"]
        }
        roles = {
            champion: (side, role)
            for side in Side
            for role, champion in game.draft.side(side).picks.items()
        }
        self._who = {number: (name, *roles[name]) for number, name in names.items()}
        self._numbers = {(side, role): number for number, (_, side, role) in self._who.items()}

    @property
    def pauses(self) -> tuple[Pause, ...]:
        return self._pauses

    def lane(self, side: Side, role: Role) -> LaneGame:
        me, them = self._numbers[side, role], self._numbers[side.opponent, role]
        return LaneGame(
            role=role,
            side=side,
            won=self._game.winner is side,
            me=self._laner(me),
            them=self._laner(them),
            minutes=tuple(
                self._minute(minute, frame["participantFrames"], me, them)
                for minute, frame in enumerate(self._frames[: LANE_MINUTES + 1])
            ),
            kills=tuple(self._kills_between(me, them)),
        )

    def jungle(self, side: Side) -> JungleGame:
        me = self._numbers[side, Role.JUNGLE]
        return JungleGame(
            champion=self._who[me][0],
            player=self._player(me),
            side=side,
            won=self._game.winner is side,
            levels=self._levels(me),
            clear=tuple(self._clear(me)),
            moves=tuple(self._moves(me, side)),
        )

    def _laner(self, number: int) -> Laner:
        buys = [
            Buy(event["timestamp"] // 1000, event["itemId"])
            for event in self._events
            if event["type"] == "ITEM_PURCHASED" and event["participantId"] == number
        ]
        finished = [b for b in buys if b.item in self._items and self._items[b.item].is_finished]
        reset = next((buy.clock for buy in buys if buy.clock > START_SHOPPING_SECONDS), None)
        return Laner(
            champion=self._who[number][0],
            player=self._player(number),
            levels=self._levels(number),
            first_reset=reset,
            items=tuple(finished),
        )

    def _player(self, number: int) -> str:
        champion, side, role = self._who[number]
        return self._game.draft.side(side).players.get(role, champion)

    def _levels(self, number: int) -> dict[int, int]:
        return {
            event["level"]: event["timestamp"] // 1000
            for event in self._events
            if event["type"] == "LEVEL_UP" and event["participantId"] == number
        }

    @staticmethod
    def _minute(minute: int, players: Json, me: int, them: int) -> LaneMinute:
        mine, theirs = players[str(me)], players[str(them)]
        return LaneMinute(
            minute,
            gold=mine["totalGold"] - theirs["totalGold"],
            cs=_cs(mine) - _cs(theirs),
            xp=mine["xp"] - theirs["xp"],
            my_level=mine["level"],
            their_level=theirs["level"],
            my_health=_health(mine),
            their_health=_health(theirs),
        )

    def _kills_between(self, me: int, them: int) -> list[LaneKill]:
        found = []
        for event in self._events:
            if event["type"] != "CHAMPION_KILL" or event["timestamp"] > LANE_MINUTES * 60_000:
                continue
            if (victim := event["victimId"]) not in (me, them):
                continue
            killers = self._killers(event)
            found.append(
                LaneKill(
                    clock=event["timestamp"] // 1000,
                    mine=victim == them,
                    alone=killers == [them if victim == me else me],
                    killers=tuple(self._who[number][0] for number in killers),
                    my_level=self._level_at(me, event["timestamp"]),
                    their_level=self._level_at(them, event["timestamp"]),
                )
            )
        return found

    def _killers(self, event: Json) -> list[int]:
        """Without the towers and minions, which have number 0."""
        numbers = (event["killerId"], *(event.get("assistingParticipantIds") or ()))
        return [number for number in numbers if number in self._who]

    def _level_at(self, number: int, timestamp: int) -> int:
        reached = self._levels(number)
        return max((level for level, at in reached.items() if at * 1000 <= timestamp), default=1)

    def _clear(self, me: int) -> list[ClearStep]:
        steps = []
        for frame in self._frames[1 : CLEAR_MINUTES + 1]:
            state = frame["participantFrames"][str(me)]
            x, y = place_on_map(state["position"])
            steps.append(
                ClearStep(
                    clock=frame["timestamp"] // 1000,
                    place=nearest_camp(x, y),
                    x=x,
                    y=y,
                    camps=round(state["jungleMinionsKilled"] / CS_PER_CAMP),
                    level=state["level"],
                )
            )
        return steps

    def _moves(self, me: int, side: Side) -> list[Move]:
        moves: list[Move] = []
        for event in self._events:
            if event["timestamp"] > MOVES_UNTIL_SECONDS * 1000:
                break
            if event["type"] == "CHAMPION_KILL":
                if me in self._killers(event):
                    moves.append(self._gank(event, me))
                elif event["victimId"] == me:
                    moves.append(self._death(event, me))
            elif event["type"] == "ELITE_MONSTER_KILL" and event["monsterType"] in MONSTERS:
                killer = self._who.get(event.get("killerId", 0))
                if killer and killer[1] is side:
                    self._add_objective(moves, event, me, side)
        return moves

    def _gank(self, event: Json, me: int) -> Move:
        at = event["timestamp"]
        side = self._who[me][1]
        victim = self._state(event["victimId"], at, place_on_map(event["position"]))
        ally = None if victim.role is Role.JUNGLE else self._numbers[side, victim.role]
        helpers = {self._who[n][0]: self._who[n][2] for n in self._killers(event) if n != me}
        spot = place_on_map(event["position"])
        lane = lane_at(*spot)
        reasons = explain_gank(
            victim, self._state(ally, at) if ally else None, self._level_at(me, at), helpers
        )
        return Move(
            at // 1000,
            what=f"Killed {victim.champion}" + (f" with {join(list(helpers))}" if helpers else ""),
            place=f"{lane} lane" if lane else describe_place(*spot),
            success=True,
            reasons=(*reasons, *self._enemy_jungler(me, at, spot)),
            lane=lane,
        )

    def _death(self, event: Json, me: int) -> Move:
        names = [self._who[number][0] for number in self._killers(event)]
        health = self._state(me, event["timestamp"]).health
        reasons = [f"{len(names)} enemies were there"] if len(names) > 1 else []
        if health is not None and health < WEAK_HEALTH:
            reasons.append(f"went in with {health:.0%} health")
        return Move(
            event["timestamp"] // 1000,
            what=f"Died to {join(names) or 'a tower or monsters'}",
            place=describe_place(*place_on_map(event["position"])),
            success=False,
            reasons=tuple(reasons),
        )

    def _add_objective(self, moves: list[Move], event: Json, me: int, side: Side) -> None:
        kind, clock = MONSTERS[event["monsterType"]], event["timestamp"] // 1000
        spot = place_on_map(event["position"])
        last = moves[-1] if moves else None
        if last and "grub" in last.what and "grub" in kind and clock - last.clock < 30:
            count = int(last.what.split()[1]) + 1 if last.what.split()[1].isdigit() else 2
            moves[-1] = replace(last, what=f"Took {count} grubs")
            return
        reasons = (
            *self._just_died(side, event),
            *self._enemy_jungler(me, event["timestamp"], spot),
        )
        moves.append(Move(clock, f"Took a {kind}", describe_place(*spot), True, reasons))

    def _just_died(self, side: Side, event: Json) -> tuple[str, ...]:
        """An objective is safest when enemies have just died."""
        dead = {
            self._who[kill["victimId"]][0]
            for kill in self._events
            if kill["type"] == "CHAMPION_KILL"
            and 0 <= event["timestamp"] - kill["timestamp"] <= 40_000
            and self._who[kill["victimId"]][1] is not side
        }
        return (f"{join(sorted(dead))} had just died",) if dead else ()

    def _enemy_jungler(self, me: int, timestamp: int, spot: tuple[float, float]) -> tuple[str, ...]:
        """Says so when the enemy jungler was on the other half of the map from here."""
        frame = self._frame_before(timestamp)
        enemy = self._numbers[self._who[me][1].opponent, Role.JUNGLE]
        if timestamp - frame["timestamp"] > FRESH_SECONDS * 1000:
            return ()
        theirs = is_top_half(*place_on_map(frame["participantFrames"][str(enemy)]["position"]))
        if theirs == is_top_half(*spot):
            return ()
        half = "top" if theirs else "bottom"
        return (f"{self._who[enemy][0]} was away, on the {half} half of the map",)

    def _frame_before(self, timestamp: int) -> Json:
        """Leaves out the very moment, when the victim has no health left."""
        return [frame for frame in self._frames if frame["timestamp"] < timestamp - 1000][-1]

    def _state(
        self, number: int, timestamp: int, place: tuple[float, float] | None = None
    ) -> LanerState:
        """Levels are known to the second. Health and position only once a minute."""
        frame = self._frame_before(timestamp)
        state = frame["participantFrames"][str(number)]
        champion, side, role = self._who[number]
        fresh = timestamp - frame["timestamp"] <= FRESH_SECONDS * 1000
        x, y = place or place_on_map(state["position"])
        level = self._level_at(number, timestamp)
        return LanerState(champion, role, side, level, _health(state) if fresh else None, x, y)


def _cs(state: Json) -> int:
    return int(state["minionsKilled"] + state["jungleMinionsKilled"])


def _health(state: Json) -> float:
    numbers = state.get("championStats", {})
    return numbers["health"] / numbers["healthMax"] if numbers.get("healthMax") else 1.0
