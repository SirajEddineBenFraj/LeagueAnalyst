"""What a team will probably ban or pick next, learned from how professionals drafted before.

Tested on unseen drafts from 2026: the real pick was among the first five guesses 52% of the time
and the real ban 56%, against 43% and 36% for guessing whatever is popular. `train` measures this
again every time.
"""

import math
from collections import defaultdict
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, field

from league_analyst.domain.draft import Action, Draft, Role, Side, TeamDraft, draft_order
from league_analyst.domain.match import Match

GUESSES = 8
CHECKED_GUESSES = 5
# What each new entry leaves of the ones before it. Teams and players change faster than the game.
GAME_MEMORY = 0.5 ** (1 / 800)
TEAM_MEMORY = 0.96
PLAYER_MEMORY = 0.97
# Entries of "what everybody does" mixed into what one team or player does.
TEAM_PRIOR, PLAYER_PRIOR = 5, 3
PAIR_PRIOR_GAMES = 8
# How much each reason counts, fitted on the 4,000 drafts before the ones it was tested on.
PICK_WEIGHTS = {"player": 0.59, "moment": 0.72, "allies": 1.16, "enemies": 0.51}
BAN_WEIGHTS = {"team": 0.43, "opponent": 0.47, "player": 0.35, "allies": 0.80, "enemies": 0.47}
NEVER = 1e-4
"""Nothing is impossible, and a logarithm needs more than zero."""

type Shares = dict[str, float]


@dataclass
class Tally:
    """Counts that forget: the newest entry weighs 1, and older ones less and less."""

    counts: dict[str, float] = field(default_factory=dict)
    newest: float = 1.0
    """Grows with every entry, which is quicker than shrinking all the others."""

    def add(self, champion: str, memory: float) -> None:
        self.newest /= memory
        self.counts[champion] = self.counts.get(champion, 0.0) + self.newest

    def shares(
        self, champions: Iterable[str], usual: Shares | None = None, prior: int = 0
    ) -> Shares:
        """Adds up to 1. Leans on what is `usual` when there is little to go on."""
        found = {
            champion: self.counts.get(champion, 0.0) / self.newest
            + (prior * usual[champion] if usual else 0.0)
            for champion in champions
        }
        total = math.fsum(found.values())
        return {c: amount / total if total else 1 / len(found) for c, amount in found.items()}


@dataclass(frozen=True)
class HabitQuality:
    """How often the real move was among the first `CHECKED_GUESSES`, on drafts it had not seen."""

    drafts: int = 0
    bans: float = 0.0
    picks: float = 0.0


@dataclass(frozen=True)
class Guess:
    champion: str
    chance: float
    reason: str


def _pair(first: str, second: str) -> str:
    return "|".join(sorted((first, second)))


@dataclass
class DraftHabits:
    """Grows game by game, like `DraftHistory`."""

    games: int = 0
    seen: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    """Games each champion was picked in."""
    together: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    apart: dict[str, int] = field(default_factory=lambda: defaultdict(int))
    """Games two champions played on the same team, and against each other."""
    roles: dict[Role, Tally] = field(default_factory=lambda: defaultdict(Tally))
    moments: dict[int, Tally] = field(default_factory=lambda: defaultdict(Tally))
    """What is picked first, second, and so on."""
    roles_at: dict[int, dict[Role, int]] = field(default_factory=lambda: defaultdict(dict))
    bans: dict[int, Tally] = field(default_factory=lambda: defaultdict(Tally))
    """Before the first pick (0), and after the sixth (1)."""
    players: dict[str, Tally] = field(default_factory=lambda: defaultdict(Tally))
    team_bans: dict[str, Tally] = field(default_factory=lambda: defaultdict(Tally))
    banned_against: dict[str, Tally] = field(default_factory=lambda: defaultdict(Tally))

    def learn(self, match: Match) -> None:
        if not match.moves:
            return
        draft, picked = match.draft, 0
        self.games += 1
        for (action, side), champion in zip(
            draft_order(match.first_pick), match.moves, strict=True
        ):
            team, opponent = draft.side(side), draft.side(side.opponent)
            if action is Action.BAN:
                round_ = int(picked > 0)
                self.bans[round_].add(champion, GAME_MEMORY)
                self.team_bans[f"{team.team}|{round_}"].add(champion, TEAM_MEMORY)
                self.banned_against[f"{opponent.team}|{round_}"].add(champion, TEAM_MEMORY)
                continue
            role = next(role for role, name in team.picks.items() if name == champion)
            self.roles[role].add(champion, GAME_MEMORY)
            self.moments[picked].add(champion, GAME_MEMORY)
            self.roles_at[picked][role] = self.roles_at[picked].get(role, 0) + 1
            if player := team.players.get(role):
                self.players[f"{player}|{role}"].add(champion, PLAYER_MEMORY)
            self.seen[champion] += 1
            for other in opponent.picks.values():
                # Counted from one side only.
                self.apart[_pair(champion, other)] += side is Side.BLUE
            for other in team.picks.values():
                self.together[_pair(champion, other)] += champion < other
            picked += 1

    def guess(
        self, draft: Draft, side: Side, action: Action, gone: Collection[str]
    ) -> tuple[Guess, ...]:
        """The most likely next moves of this side, the likeliest first."""
        left = [champion for champion in self.seen if champion not in gone]
        if not left:
            return ()
        team, opponent = draft.side(side), draft.side(side.opponent)
        picked = len(team.picks) + len(opponent.picks)
        # A ban is aimed at what the other team would pick.
        picker, other = (team, opponent) if action is Action.PICK else (opponent, team)
        by_player = self._by_player(picker, picked, left)
        facts: dict[str, Shares] = {"player": by_player}
        if action is Action.PICK:
            facts["moment"] = self.moments[picked].shares(left)
        else:
            round_ = int(picked > 0)
            usual = self.bans[round_].shares(left)
            for name, tallies, who in (
                ("team", self.team_bans, team.team),
                ("opponent", self.banned_against, opponent.team),
            ):
                known = tallies.get(f"{who}|{round_}", Tally())
                facts[name] = known.shares(left, usual, TEAM_PRIOR)
        weights = PICK_WEIGHTS if action is Action.PICK else BAN_WEIGHTS
        parts = {
            champion: {
                **{
                    n: weights[n] * math.log(shares[champion] + NEVER)
                    for n, shares in facts.items()
                },
                "allies": weights["allies"] * self._fit(champion, picker, self.together),
                "enemies": weights["enemies"] * self._fit(champion, other, self.apart),
            }
            for champion in left
        }
        scores = {champion: math.fsum(part.values()) for champion, part in parts.items()}
        best = max(scores.values())
        odds = {champion: math.exp(score - best) for champion, score in scores.items()}
        total = math.fsum(odds.values())
        average = {
            name: math.fsum(odds[c] * parts[c][name] for c in left) / total for name in weights
        }
        likeliest = sorted(left, key=odds.__getitem__, reverse=True)[:GUESSES]
        return tuple(
            Guess(
                champion,
                odds[champion] / total,
                self._reason(
                    max(weights, key=lambda name: parts[champion][name] - average[name]),
                    champion,
                    action,
                    (team, opponent),
                    picked,
                ),
            )
            for champion in likeliest
        )

    def _by_player(self, picker: TeamDraft, picked: int, left: Collection[str]) -> Shares:
        """What the players without a champion would take, weighted by whose turn it usually is."""
        at = self.roles_at.get(min(picked, 9), {})
        turns = {role: at.get(role, 0) + 1 for role in picker.open_roles or tuple(Role)}
        total = sum(turns.values())
        found = dict.fromkeys(left, 0.0)
        for role, turn in turns.items():
            for champion, share in self._pool(picker, role, left).items():
                found[champion] += turn / total * share
        return found

    def _pool(self, team: TeamDraft, role: Role, left: Collection[str]) -> Shares:
        usual = self.roles[role].shares(left)
        known = self.players.get(f"{team.players.get(role)}|{role}", Tally())
        return known.shares(left, usual, PLAYER_PRIOR)

    def _fit(self, champion: str, team: TeamDraft, games: Mapping[str, int]) -> float:
        """Above 0 when it is picked with, or into, these champions more than chance explains."""
        return math.fsum(self._lift(champion, other, games) for other in team.picks.values())

    def _lift(self, champion: str, other: str, games: Mapping[str, int]) -> float:
        expected = self.seen.get(champion, 0) * self.seen.get(other, 0) / max(self.games, 1) / 2
        found = games.get(_pair(champion, other), 0)
        return math.log((found + PAIR_PRIOR_GAMES) / (expected + PAIR_PRIOR_GAMES))

    def _reason(
        self,
        name: str,
        champion: str,
        action: Action,
        teams: tuple[TeamDraft, TeamDraft],
        picked: int,
    ) -> str:
        team, opponent = teams
        picker, other = (team, opponent) if action is Action.PICK else (opponent, team)

        def closest(side: TeamDraft, games: Mapping[str, int]) -> str:
            return max(side.picks.values(), key=lambda each: self._lift(champion, each, games))

        if name == "allies" and picker.picks:
            goes = "Goes" if action is Action.PICK else "Would go"
            return f"{goes} with {closest(picker, self.together)}"
        if name == "enemies" and other.picks:
            return f"An answer to {closest(other, self.apart)}"
        if name == "team":
            return f"{team.team} ban it often"
        if name == "opponent":
            return f"Often banned against {opponent.team}"
        if name == "moment":
            return "Often the first pick" if picked == 0 else "Usually goes around now"
        pools = {role: self._pool(picker, role, [*self.seen]) for role in picker.open_roles}
        role = max(pools, key=lambda each: pools[each][champion])
        player = picker.players.get(role)
        known = self.players.get(f"{player}|{role}", Tally()).counts
        return f"{player} plays it" if champion in known else f"Popular {role} pick"
