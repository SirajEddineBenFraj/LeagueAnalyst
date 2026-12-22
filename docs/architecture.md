# Architecture

LeagueAnalyst uses ports and adapters. The rules of the analysis sit in the middle and know nothing about files, video or web pages.

```
interface  ->  infrastructure  ->  application  ->  domain
CLI, web app    CSV, replays, OCR   use cases, ports  pure rules
```

| Layer | Holds | May import |
|---|---|---|
| `domain` | Drafts, timelines, fights, review rules | Standard library only |
| `application` | Use cases, and the ports (protocols) they need | `domain` |
| `infrastructure` | Adapters that fill the ports | `application`, `domain`, any library |
| `interface` | Command line, web server and web pages; wires everything together | Everything |

`tests/test_architecture.py` fails when an import points outwards.

## SOLID, concretely

- **Single responsibility:** reading the screen, cleaning the readings, and judging the game are separate modules.
- **Open/closed:** a new review rule is a new class in the rule list. Existing rules don't change.
- **Liskov substitution:** tests swap real adapters for small fakes without touching the use cases.
- **Interface segregation:** each port has only the methods one use case needs.
- **Dependency inversion:** use cases receive ports, and only the interface layer picks the real adapters.

## One report, three sources

A replay, a video and a professional game go through different readers, but all end in the same `Recording`, and `build_report` turns that into the same `GameReport`. Nothing after that point knows where a game came from.

```
.rofl file + Riot timeline  ->  RoflReader       \
                                                  Recording  ->  build_report  ->  GameReport
tournament video            ->  BroadcastReader  /
Leaguepedia + broadcast     ->  LeaguepediaReader
```

## The web app

`interface/web.py` serves a small JSON API and the pages in `interface/web/`, which are plain JavaScript modules with no build step. It answers this computer only, and refuses changes requested by other websites. Each part of the app has its own small API module next to it (`pro_api`, `scout_api`, `builds_api`, `fights_api`, `series_api`, `videos_api`, `data_api`). Everything people save themselves (preps, squads, plays, draft plans, tier lists) goes through one class, `SavedApi`, which checks it against its domain class.

Slow work runs in the background (`jobs.py`). The page asks again until it is done, and shows what is ready in the meantime.

`updates.py` lists what a full update does, one step after the other. The Data page and the commands both use it. Whatever keeps professional games or models in memory looks at the date of its file, so an update shows up without a restart.

Online drafts are served by a second server that only knows rooms. It starts when the user shares a room, so other people can never reach the app itself.

Three modules hold everything that moves, and each of them respects the system setting for reduced motion:

- `travel.js` takes you from page to page. The new page is built and painted out of sight, and opens out of what you pressed once it is complete. Nothing arrives in pieces: a page waits for every answer asked for with `api()`, unless it is marked `late`.
- `draftfx.js` is a pick and a ban: the champion flies to its place, and the odds follow.
- `fx.js` has the parts they share: springs, sliding tabs, numbers that roll, and the dithered portraits and grain.

## What it learns

`train` reads every game once, oldest first, and fills one `Knowledge`. Every number that says how good a model is comes from the newest fifth of the games, before the model has learned them.

| Part | Answers |
|---|---|
| `draft_history` | How strong are these teams, players and champions right now? |
| `draft_habits` | What will this team ban or pick next? |
| `draft_timing` | Does this draft get better or worse with time? |
| `win_probability` | Who wins from here, given the gold? |

## Outside services

| Service | Used for | How it is treated |
|---|---|---|
| Leaguepedia | Professional game data, broadcast links, items | One question at a time, spaced out, kept forever or for a day |
| OP.GG | Ranked builds, tier lists, and the champion pools of Riot IDs you type in | Kept for a day, and older answers are used if it is down |
| YouTube | Playing videos, and finding them with a key | Official player and search only |
| League itself | Playing your replays at a moment | Only on this computer, and only when you press the button |
| Riot | Your own replays, Challenger games | Needs a key, waits when the key's limit is reached |
