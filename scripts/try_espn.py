"""Try soccerdata's ESPN reader: one season schedule, then player stats for 2 matches.

Run:  uv run python scripts/try_espn.py
"""

import time

import pandas as pd
import soccerdata as sd

pd.set_option("display.width", 200)
pd.set_option("display.max_columns", 60)

espn = sd.ESPN("ENG-Premier League", "2425")

try:
    t0 = time.monotonic()
    schedule = espn.read_schedule()  # about one request per matchday
    print(f"schedule: {schedule.shape} in {time.monotonic() - t0:.0f}s")
    print(schedule.head(3))

    ids = schedule["game_id"].head(2).tolist()
    t0 = time.monotonic()
    lineups = espn.read_lineup(match_id=ids)  # one request per match
    print(f"\nlineups for 2 matches: {lineups.shape} in {time.monotonic() - t0:.0f}s")
    print("\ncolumns:", list(lineups.columns))
    print(lineups.head(5))
except Exception as exc:  # noqa: BLE001 - try-out script: show what failed
    print(f"\nFAILED: {type(exc).__name__}: {exc}")
