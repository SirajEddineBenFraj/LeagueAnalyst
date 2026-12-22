# Contributing

## Branches

`main` always works. Every change starts from it on a short-lived branch and returns through a pull request.

| Prefix | For | Example |
|---|---|---|
| `feat/` | new behaviour | `feat/draft-analysis` |
| `fix/` | a bug | `fix/clock-after-pause` |
| `docs/` | documentation only | `docs/getting-started` |
| `refactor/` | same behaviour, better code | `refactor/split-timeline` |
| `test/` | tests only | `test/minimap-gaps` |
| `chore/` | tooling and housekeeping | `chore/project-setup` |

## Commits

[Conventional Commits](https://www.conventionalcommits.org): `type(scope): what it does`, in the imperative and under 72 characters. One commit is one idea.

```
feat(draft): score champion pairs against their expected win rate
fix(video): ignore clock readings shown during replays
```

## Checks

```
ruff check . && ruff format --check . && mypy
pytest -n auto
node --test tests/browser/app.test.mjs
```

The last one uses the app with a real mouse, on an invented season and without the Internet. It needs Node 22 and an installed Chrome or Edge, and finds `python` in the active environment.

## Pull requests

1. Title in the same format as a commit, because it becomes the commit on `main`.
2. CI has to pass.
3. Squash and merge, then delete the branch.

## Where code goes

Dependencies only point inwards, and `tests/test_architecture.py` fails if they don't. See [docs/architecture.md](docs/architecture.md).
