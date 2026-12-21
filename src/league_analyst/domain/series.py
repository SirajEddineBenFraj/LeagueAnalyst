"""A best-of-one, three or five, with champions that can only be played once."""

from dataclasses import dataclass, field, replace

from league_analyst.domain.draft import Action, Role, Side, draft_order

LENGTHS = (1, 3, 5)


@dataclass(frozen=True)
class Team:
    name: str
    players: dict[Role, str] = field(default_factory=dict)


@dataclass(frozen=True)
class SeriesGame:
    champions: tuple[str, ...] = ()
    """Bans and picks so far, in draft order."""
    first_team_side: Side = Side.BLUE
    first_pick: Side = Side.BLUE
    """Since 2026, teams choose between a side and the first pick, so red often picks first."""
    won_by_first_team: bool | None = None
    note: str = ""

    @property
    def picks(self) -> tuple[str, ...]:
        order = draft_order(Side.BLUE)
        moves = zip(order, self.champions, strict=False)
        return tuple(champion for (action, _), champion in moves if action is Action.PICK)

    @property
    def is_drafted(self) -> bool:
        return len(self.champions) == len(draft_order(Side.BLUE))


@dataclass(frozen=True)
class Series:
    name: str
    teams: tuple[Team, Team]
    best_of: int = 5
    fearless: bool = True
    games: tuple[SeriesGame, ...] = (SeriesGame(),)

    def __post_init__(self) -> None:
        if self.best_of not in LENGTHS:
            raise ValueError("A series is a best of 1, 3 or 5")
        if not 1 <= len(self.games) <= self.best_of:
            raise ValueError(f"This series has 1 to {self.best_of} games")
        for number, game in enumerate(self.games):
            if len(game.champions) > len(draft_order(Side.BLUE)):
                raise ValueError(f"Game {number + 1} has too many bans and picks")
            used = [*self.used_before(number), *game.champions]
            if len(set(used)) != len(used):
                raise ValueError(f"Game {number + 1} repeats a champion that is gone")

    def used_before(self, number: int) -> tuple[str, ...]:
        """Fearless takes away every champion either team has played. Bans come back."""
        if not self.fearless:
            return ()
        return tuple(champion for game in self.games[:number] for champion in game.picks)

    @property
    def score(self) -> tuple[int, int]:
        results = [game.won_by_first_team for game in self.games]
        return results.count(True), results.count(False)

    @property
    def is_over(self) -> bool:
        return max(self.score) > self.best_of // 2

    def with_move(self, champion: str) -> "Series":
        """Adds the next ban or pick to the last game."""
        *before, game = self.games
        if game.is_drafted:
            raise ValueError("This draft is finished")
        return replace(self, games=(*before, replace(game, champions=(*game.champions, champion))))

    def with_first_pick(self, side: Side) -> "Series":
        *before, game = self.games
        if game.champions:
            raise ValueError("The draft has already started")
        return replace(self, games=(*before, replace(game, first_pick=side)))

    def with_result(self, won_by_first_team: bool) -> "Series":
        """Ends the last game, and starts the next one with the sides swapped."""
        *before, game = self.games
        if not game.is_drafted:
            raise ValueError("Finish the draft first")
        ended = replace(self, games=(*before, replace(game, won_by_first_team=won_by_first_team)))
        if ended.is_over or len(ended.games) == self.best_of:
            return ended
        following = SeriesGame(first_team_side=game.first_team_side.opponent)
        return replace(ended, games=(*ended.games, following))
