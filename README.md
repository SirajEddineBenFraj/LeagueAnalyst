# LeagueAnalyst

Give it a League of Legends tournament VOD. It tells you who won the draft, how each team's chance to win moved, and which decisions were good or questionable, in a dashboard that follows the video.

![The dashboard: video, win graph, minimap and decisions side by side](docs/dashboard.jpg)

*The picture shows the generated demo match, not a real game.*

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

3. Review a game, then open the dashboard:

   ```powershell
   league-analyst review vods\game.mp4 --teams "Gen.G" "Bilibili Gaming" --start 0:55:00 --end 1:35:00
   league-analyst dashboard
   ```

   Blue side comes first. Write team names the way Oracle's Elixir does, or their strength is unknown. Trim a series to one game with `--start` and `--end`.

**No VOD at hand?** Make a demo match: `python -m tests.synthetic_vod vods/demo.webm` (after `pip install -e ".[dev]"`).

## What it can do

| | |
|---|---|
| **Draft** | Scores champions, pairs and lane matchups against thousands of professional games. The *Draft lab* page works without a video. |
| **Video** | Reads the clock, gold, kills, towers, dragons and all ten champions. Skips replays and pauses. |
| **Map** | Follows champions on the minimap, to see who was at each fight. |
| **Decisions** | Flags outnumbered fights, fight wins that led to nothing, lost leads and good trades, each with a reason and advice. |

## How far to trust it

Measured on professional games from 2025 and 2026 that the models had never seen:

| Question | Right | Always guessing blue |
|---|---|---|
| Who wins, before the game? | 66.3% of 3,376 games | about 53% |
| Who wins, from the gold at minutes 10 to 25? | 76.9% of 15,028 moments | about 53% |

- **Who is playing matters far more than what they pick.** A finished draft moves the win chance by about 3 points on average, and by more than 8 in 1 draft out of 20.
- **What counts in a draft is how champions are doing right now.** Pairs and lane matchups add a little. How well a player knows their champion adds nothing measurable at professional level.
- **"Questionable" is not "wrong".** A broadcast has no voice chat and shows one part of the map at a time.
- **Barons aren't read yet.** They only show up through the gold they bring.
- **Champions newer than the detector** (Locke, Yunara and Zaahen) are missing from the map.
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
- Champion names and icons from Riot's Data Dragon.

LeagueAnalyst isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games and all associated properties are trademarks or registered trademarks of Riot Games, Inc.
