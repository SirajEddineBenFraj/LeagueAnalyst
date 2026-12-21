# LeagueAnalyst

Reviews League of Legends games like an analyst would: who won the draft, which moments decided the game, which fights weren't worth taking, and what each player should work on. It reads League replay files and tournament videos.

![The draft room: ten champion cards, the live win chance and the best next picks](docs/draft-room.jpg)

![The map: champions, turning points, and whether a fight was worth it](docs/map.jpg)

*The map picture uses a simulated game.*

## Get started

You need Python 3.12 or newer. These commands are for PowerShell on Windows.

1. Install the project:

   ```powershell
   git clone https://github.com/SirajEddineBenFraj/LeagueAnalyst.git
   cd LeagueAnalyst
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   pip install -e ".[minimap]"
   ```

2. Download the match data, champion icons and minimap detector (about 185 MB), then learn from past games:

   ```powershell
   league-analyst fetch 2025 2026
   league-analyst fetch-vision
   league-analyst train
   ```

   If Google Drive refuses the match data, the message tells you how to add it by hand.

3. Open the app:

   ```powershell
   league-analyst app
   ```

### Get the map and turning points for replays

A replay file shows the draft and final numbers by itself. Its minute-by-minute data is encrypted, so the rest comes from Riot's official match service, which needs a free key:

1. Sign in at [developer.riotgames.com](https://developer.riotgames.com) and copy your key.
2. Save it in a text file called `riot-key.txt` in the `data` folder. Git ignores that folder.

Development keys last 24 hours. Reviewed games are saved, so they keep working after that. Riot keeps timelines for about a year, and has none for games on tournament servers.

## What it can do

| | |
|---|---|
| **Draft room** | The win chance after every ban and pick, the best next moves, first pick for either side, and fearless series. |
| **Replays** | Lists the replays on your computer, knows which player is you, and opens any `.rofl` file you drop on it. |
| **Map** | Plays the game back with every champion, kill, tower and objective. |
| **Turning points** | The moments that moved the win chance most, whether each fight was worth taking, and whether fights, objectives or farming won the game. |
| **Players** | How everyone compares with professionals in their role, their costliest deaths, and what to work on first. |
| **Tournament videos** | Reads the scoreboard, champions and minimap from a broadcast, and keeps everything in step with the video. |

Everything also works from the command line: `league-analyst draft`, `league-analyst review game.rofl`, and `league-analyst review vods\game.mp4 --teams "Gen.G" "Bilibili Gaming" --start 0:55:00 --end 1:35:00`. Blue side comes first.

**No video at hand?** Make a demo match with `python -m tests.synthetic_vod vods/demo.webm` (after `pip install -e ".[dev]"`).

### Was that fight worth it?

The app takes the win chance before a fight, after it, and what it would have been if the fight had gone the other way. From these it works out how often the fight had to succeed to be a good idea. A team that is ahead has more to lose than to gain, so it needs better odds than an even fight gives.

## How far to trust it

Measured on professional games from 2025 and 2026 that the models had never seen:

| Question | Right | Always guessing blue |
|---|---|---|
| Who wins, before the game? | 66.3% of 3,376 games | about 53% |
| Who wins, from the gold at minutes 10 to 25? | 76.9% of 15,028 moments | about 53% |

- **Who is playing matters far more than what they pick.** A finished draft moves the win chance by about 3 points on average, and by more than 8 in 1 draft out of 20.
- **What counts in a draft is how champions are doing right now.** Pairs and lane matchups add a little. How well a player knows their champion adds nothing measurable at professional level.
- **It learned from professional games.** In solo queue, leads are lost more often, so a real win chance is closer to even than the one shown.
- **"Questionable" is not "wrong".** Nobody's voice chat, cooldowns or plans are in the data.
- **On the replay map, positions are exact once a minute and at every kill.** In between, champions move in a straight line.
- **In videos,** Barons only show up through the gold they bring, and champions newer than the detector (Locke, Yunara and Zaahen) are missing from the map.
- **Past games know their own result.** Reviewing a game that is also in the match data makes its draft score slightly too sure.

## Another tournament

Each broadcast puts its numbers in different places. Copy [layouts/worlds-2026.json](layouts/worlds-2026.json), change the boxes (`[x, y, width, height]` in a 1920x1080 frame), and pass `--layout your-file-name`.

## More

- [How the code is organised](docs/architecture.md)
- [Learn Python with this project](docs/learning-path.md)
- [Branches, commits and pull requests](CONTRIBUTING.md)

## Credits

- Match data by [Oracle's Elixir](https://oracleselixir.com), compiled by Tim Sevenhuysen.
- Minimap detector by [boboyes](https://huggingface.co/boboyes/leagueoflegends-minimap-detection), CC BY-NC 4.0: non-commercial use only. It runs on [Ultralytics](https://github.com/ultralytics/ultralytics), which is AGPL-3.0. Both are optional and are not part of this repository.
- Champion names, icons and art, and the map, from Riot's Data Dragon.

LeagueAnalyst isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games and all associated properties are trademarks or registered trademarks of Riot Games, Inc.
