"""Finds the replays saved on this computer, and works out whose computer it is."""

from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from pathlib import Path

from league_analyst.domain.players import PlayerResult
from league_analyst.infrastructure.champions import ChampionCatalog
from league_analyst.infrastructure.rofl import Replay, ReplayError, read_replay

FEWEST_GAMES_TO_BE_SURE = 4


@dataclass(frozen=True)
class SavedReplay:
    path: Path
    saved_at: datetime
    seconds: float
    me: PlayerResult | None
    """How the owner of this computer did."""
    champions: tuple[str, ...]
    """Blue's five, then red's."""
    patch: str | None = None


def league_folders() -> tuple[Path, ...]:
    home = Path.home()
    return tuple(
        documents / "League of Legends" / "Replays"
        for documents in (home / "Documents", home / "OneDrive" / "Documents")
    )


@dataclass
class ReplayLibrary:
    folders: Sequence[Path]
    catalog: ChampionCatalog
    _read: dict[tuple[Path, float], Replay | None] = field(default_factory=dict)

    def replays(self) -> list[SavedReplay]:
        """Newest first. Files that are not full games are left out."""
        found = [(path, replay) for path in self._files() if (replay := self._open(path))]
        mine = self._owner([replay for _, replay in found])
        return [
            SavedReplay(
                path,
                datetime.fromtimestamp(path.stat().st_mtime),
                replay.seconds,
                self._player(replay, mine),
                tuple(self._name(player.champion) for player in replay.players),
                replay.patch,
            )
            for path, replay in found
        ]

    def find(self, name: str) -> Path | None:
        """Only finds files in the replay folders, whatever the name contains."""
        return next((path for path in self._files() if path.name == name), None)

    def _files(self) -> list[Path]:
        files = [file for folder in self.folders for file in folder.glob("*.rofl")]
        return sorted(files, key=lambda file: file.stat().st_mtime, reverse=True)

    def _open(self, path: Path) -> Replay | None:
        version = (path, path.stat().st_mtime)
        if version not in self._read:
            try:
                self._read[version] = read_replay(path)
            except ReplayError:
                self._read[version] = None
        return self._read[version]

    @staticmethod
    def _owner(replays: Sequence[Replay]) -> set[str]:
        """The accounts that together cover the most replays without ever meeting each other.

        Friends show up in the same games. A second account of the same person never does.
        """
        games = [set(replay.accounts) - {""} for replay in replays]
        counts = Counter(account for game in games for account in game).most_common()
        regulars = [account for account, count in counts if count >= FEWEST_GAMES_TO_BE_SURE]
        groups = []
        for first in regulars:
            group = {first}
            for account in regulars:
                if not any(account in game and game & group for game in games):
                    group.add(account)
            groups.append(group)
        return max(groups, key=lambda g: sum(bool(game & g) for game in games), default=set())

    def _player(self, replay: Replay, mine: set[str]) -> PlayerResult | None:
        for player, account in zip(replay.players, replay.accounts, strict=True):
            if account in mine:
                return replace(player, champion=self._name(player.champion))
        return None

    def _name(self, key: str) -> str:
        return self.catalog.display_name(key) or key
