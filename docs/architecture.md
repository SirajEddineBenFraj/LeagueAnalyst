# Architecture

LeagueAnalyst uses ports and adapters. The rules of the analysis sit in the middle and know nothing about files, video or web pages.

```
interface  ->  infrastructure  ->  application  ->  domain
CLI, dashboard  CSV, OpenCV, OCR    use cases, ports  pure rules
```

| Layer | Holds | May import |
|---|---|---|
| `domain` | Drafts, timelines, fights, review rules | Standard library only |
| `application` | Use cases, and the ports (protocols) they need | `domain` |
| `infrastructure` | Adapters that fill the ports | `application`, `domain`, any library |
| `interface` | Command line and dashboard; wires everything together | Everything |

`tests/test_architecture.py` fails when an import points outwards.

## SOLID, concretely

- **Single responsibility:** reading the screen, cleaning the readings, and judging the game are separate modules.
- **Open/closed:** a new review rule is a new class in the rule list. Existing rules don't change.
- **Liskov substitution:** tests swap real adapters for small fakes without touching the use cases.
- **Interface segregation:** each port has only the methods one use case needs.
- **Dependency inversion:** use cases receive ports, and only the interface layer picks the real adapters.
