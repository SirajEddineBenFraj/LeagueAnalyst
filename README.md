# LeagueAnalyst

Prepares and reviews League of Legends games like an analyst would: how to beat the next opponent, how to draft a series, how to play a matchup, what to build, which moments decided a game, and which fights were worth taking.

![The home page: the next opponent, how far the preparation is, and your team](docs/home.jpg)

![An opponent: their record, how to beat them, their habits, and what each player picks](docs/opponent.jpg)

![The draft room: ten champions with the live win chance between them](docs/draft-room.jpg)

![What the app learned from, how often it is right, and whether 70% really means 70%](docs/data.jpg)

![The playbook: a dragon setup on the map, with walking times](docs/playbook.jpg)

![A matchup: K'Sante against Rumble in 948 professional games](docs/matchup.jpg)

![The fight lab: champions on the map, the odds, and what would improve them](docs/fight-lab.jpg)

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

2. Open the app:

   ```powershell
   league-analyst app
   ```

3. Press **Set up LeagueAnalyst**. It downloads the match data and champion icons (about 170 MB) and learns from every game, which takes a few minutes. Google Drive often refuses to give the match data to an app. The same page then has a link to the file and a button to add it yourself.

4. For the odds of fights, open **Data** and press **Learn fights**. It collects 900 professional games from Leaguepedia (about 80 MB) at a gentle pace, so it takes around eight minutes.

Later, **Get the newest games** on that page brings everything up to date. To review tournament videos with a map, also run `league-analyst fetch-vision` once, which adds the minimap detector.

### Optional keys

All of these are free, and git ignores the `data` folder they go in.

| File | What it adds |
|---|---|
| `data/riot-key.txt` | The map, fights and turning points for your own replays, and Challenger games for matchups that professionals never played. |
| `data/youtube-key.txt` | Finds videos that follow one player through a matchup. Without it, the app opens the right search and you paste the link. |

### Get the map and turning points for replays

A replay file shows the draft and final numbers by itself. Its minute-by-minute data is encrypted, so the rest comes from Riot's official match service, which needs a free key:

1. Sign in at [developer.riotgames.com](https://developer.riotgames.com) and copy your key.
2. Save it in a text file called `riot-key.txt` in the `data` folder. Git ignores that folder.

Development keys last 24 hours. Reviewed games are saved, so they keep working after that. Riot keeps timelines for about a year, and has none for games on tournament servers.

## What it can do

| | |
|---|---|
| **Opponents** | One page for each team you play. It reads their latest 40 professional games: how to beat them, when to be careful, what they ban, what each player picks, where their jungler goes, and which of your champions they have an answer to. Add your bans, notes, scrims and plays, and print it as a sheet. Teams without professional games are scouted from their Riot IDs. |
| **My team** | What each of your players is ready to play. The draft room marks these champions, and the opponent's too. |
| **Playbook** | Champions, wards, arrows and notes on the map, told in steps that play one after the other, with walking times. |
| **Draft room** | Plans a best of 1, 3 or 5 with fearless rules and either side picking first, saves every plan, and shows the win chance after every ban and pick. Press a champion for its lane plan: items, skill points, runes and what to change. When a finished draft clearly gets better or worse with time, it says so. |
| **What they will do next** | Shows the likeliest next ban or pick of either team with its chance and the reason, such as "Knight plays it" or "T1 ban it often". |
| **Practice drafts** | The app drafts for the other team, the way that team really does. |
| **Online drafts** | Opens a room with a link for the other team, a clock for each turn, and spectators. |
| **Games like yours** | Finds professional games with the most champions in common with your draft, from either side. |
| **Matchups** | How a lane or a jungle duel goes in every professional game, when each side gets stronger, and games to watch that both sides won. Junglers get their clear, and the reasons behind each move. |
| **Builds** | What Master players and above build, what changes against an opponent, what professionals bought lately, and what to buy with the gold you have right now. |
| **Tier lists** | Ranked and professional champions, duos and items, how much each item adds, and your own lists by drag and drop. |
| **Pro games** | 21,000 professional games. Open one to watch its official broadcast with every turning point marked and explained. |
| **Fights** | The odds of every fight before it started, and what would have helped. In the fight lab, set up two full teams with exact items, levels, health and teleports, and drag them on the map. |
| **Data and accuracy** | Gets the newest games with one press, and shows how often each prediction was right. |
| **My games** | Lists the replays on your computer, knows which player is you, compares everyone with professionals, and opens any `.rofl` file or tournament video. **Watch in League** plays your replay in the game itself, at the same moment and with the camera on you. |

Press Ctrl K to search for everything. A search like `vi xin` opens that matchup.

Everything also works from the command line: `league-analyst fetch 2025 2026`, `league-analyst train`, `league-analyst draft`, `league-analyst review game.rofl`, and `league-analyst review vods\game.mp4 --teams "Gen.G" "Bilibili Gaming" --start 0:55:00 --end 1:35:00`. Blue side comes first.

**No video at hand?** Make a demo match with `python -m tests.synthetic_vod vods/demo.webm` (after `pip install -e ".[dev]"`).

### Watch your replays in League

The **Watch in League** button needs one line in League's settings. Close League, open `Config\game.cfg` in your League of Legends folder, and add `EnableReplayApi=1` under `[General]`. League only plays replays of the patch it is on. For older ones, the app says which patch they need instead of showing the button.

### Draft against someone online

Press **Draft online** in the draft room. For someone on your network, share the link it gives you. For anyone else, install Cloudflare's free tunnel first with `winget install Cloudflare.cloudflared`. Guests only ever reach the draft room, and nothing else on your computer.

### Was that fight worth it?

The app takes the win chance before a fight, after it, and what it would have been if the fight had gone the other way. From these it works out how often the fight had to succeed to be a good idea. A team that is ahead has more to lose than to gain, so it needs better odds than an even fight gives.

### Could we have won that fight?

A model learned from thousands of fights in professional games, using only what was known before the first death. Five facts predicted the winner: who could arrive in time with how much health, the value of everyone's items, levels, how tough each team was against the other's kind of damage, and whose half of the map it was. The app shows the odds, and works out what would have changed them: "wait 26 seconds for Vayne", "let Cho'Gath heal first", "take it closer to your base".

Tight formations, carries standing behind, surrounding, ultimates and unspent gold were tested as well. None of them improved the predictions, so the app gives no advice on them. Positions are only recorded once a minute, which is too rarely to see a formation.

## How far to trust it

Measured on professional games from 2025 and 2026 that the models had never seen:

| Question | Right | Always guessing blue |
|---|---|---|
| Who wins, before the game? | 66.3% of 3,376 games | about 53% |
| Who wins, from the gold at minutes 10 to 25? | 76.9% of 15,028 moments | about 53% |
| Who wins a fight, knowing where everyone is? | 67.9% of 1,307 fights | about 54% |
| Who wins a fight, from items and levels only? | 65.1% of 3,276 fights | about 54% |

For the next move in a draft, the comparison is guessing whatever is popular:

| Question | Among the first five guesses | Popular champions |
|---|---|---|
| What do they pick next? | 52% of the time | 43% |
| What do they ban next? | 56% of the time | 36% |

- **A 70% really means about 70%.** The Data page compares what the app said with what happened, in steps of ten percent.

- **Who is playing matters far more than what they pick.** A finished draft moves the win chance by about 3 points on average, and by more than 8 in 1 draft out of 20.
- **Some drafts want a long game.** Among the drafts that lean the most, the side that should be better late won 38% of games under 27 minutes and 54% of games over 36. Other drafts get no verdict.
- **What counts in a draft is how champions are doing right now.** Pairs and lane matchups add a little. How well a player knows their champion adds nothing measurable at professional level.
- **It learned from professional games.** In solo queue, leads are lost more often, so a real win chance is closer to even than the one shown.
- **"Questionable" is not "wrong".** Nobody's voice chat, cooldowns or plans are in the data.
- **"Master and above" is about the top 1% of players.** Builds against one opponent use every rank, because there would be too few games otherwise.
- **An opponent's habits are only stated when luck can't explain them.** "They ban Orianna in 35% of drafts, others in 15%" is a habit. A champion everybody bans is not. Ban targets are the champions a player both picks often and wins with.
- **"They have the answer" means your champion clearly loses that lane matchup in professional games.** With few games, nothing is shown.
- **Walking times in the playbook are estimates:** a straight line plus a fifth, at normal speed with boots.
- **A matchup's timings come from eight watched games.** A pattern is only stated when at least three quarters of them agree.
- **Tier lists show what wins, not why.** Late items look better than they are, because teams that are ahead reach them more often.
- **Broadcast times can be off by a few seconds.** Two buttons under the video correct it. A broadcast also chooses what to show, so a lane is not always on screen.
- **LPL games have no map.** Riot doesn't share their data.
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
- Professional game data and broadcast links from [Leaguepedia](https://lol.fandom.com), under CC BY-SA 3.0. Broadcasts play in YouTube's own player and are never downloaded.
- Ranked builds, tier lists and player pools from [OP.GG](https://op.gg).
- Champion names, icons and art, and the map, from Riot's Data Dragon.

LeagueAnalyst isn't endorsed by Riot Games and doesn't reflect the views or opinions of Riot Games or anyone officially involved in producing or managing Riot Games properties. Riot Games and all associated properties are trademarks or registered trademarks of Riot Games, Inc.
