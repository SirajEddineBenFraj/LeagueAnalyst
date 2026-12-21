# Learn Python with this project

Read the files in this order. Each one adds a few new ideas and has something to try. Run `pytest` after every change: the tests tell you what broke.

| Step | Read | What you learn | Try this |
|---|---|---|---|
| 1 | [`domain/draft.py`](../src/league_analyst/domain/draft.py) | Classes, enums, type hints, raising errors | Add a `champions` property to `Draft` that returns all ten names |
| 2 | [`domain/hud.py`](../src/league_analyst/domain/hud.py) | Functions, `None`, regular expressions | Make `parse_gold_and_towers` accept a comma, as in `64,0K7`, and add a test for it |
| 3 | [`domain/draft_history.py`](../src/league_analyst/domain/draft_history.py) | Dictionaries, loops, simple statistics | Change `PAIR_PRIOR_GAMES` to 0, retrain, and see which pairs now look unbeatable, and why that is wrong |
| 4 | [`domain/timeline.py`](../src/league_analyst/domain/timeline.py) | Lists, functions passed to functions, algorithms | Work through `longest_chain` on paper with the numbers 1, 2, 9, 3, 4 |
| 5 | [`domain/review.py`](../src/league_analyst/domain/review.py) | Protocols, generators, open/closed design | Write your own rule (see below) |
| 6 | [`infrastructure/oracles_elixir.py`](../src/league_analyst/infrastructure/oracles_elixir.py) | Files and pandas | Print the ten champions with the best edge over at least 300 games |
| 7 | [`infrastructure/hud_reader.py`](../src/league_analyst/infrastructure/hud_reader.py) | Images as arrays of numbers, OCR | Save each box as a picture with `cv2.imwrite` and look at what the reader sees |
| 8 | [`infrastructure/riot_timeline.py`](../src/league_analyst/infrastructure/riot_timeline.py) | Working with JSON from a web service | Add Rift Heralds to the team totals |
| 9 | [`interface/web.py`](../src/league_analyst/interface/web.py) | Building a web server in Python | Add an address that returns the ten champions with the best recent form |

## Write your own rule

Good first idea: *a team gets a tower within 30 seconds of killing someone*.

1. In `domain/review.py`, add a class with a `review(self, game)` method that yields `game.finding(...)`. `ConversionRule` is a good model.
2. Add it to `RULES`. Nothing else changes.
3. Add a test in `tests/domain/test_review.py`. The `play` helper builds a small game in one line.
4. Commit it on a branch called `feat/quick-tower-rule`, as described in [CONTRIBUTING.md](../CONTRIBUTING.md).
