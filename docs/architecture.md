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

## One report, two sources

A replay and a video go through different readers, but both end in the same `Recording`, and `build_report` turns that into the same `GameReport`. Nothing after that point knows where a game came from.

```
.rofl file + Riot timeline  ->  RoflReader       \
                                                  Recording  ->  build_report  ->  GameReport
tournament video            ->  BroadcastReader  /
```

## The web app

`interface/web.py` serves a small JSON API and the pages in `interface/web/`, which are plain JavaScript modules with no build step. It answers this computer only, and refuses changes requested by other websites.
