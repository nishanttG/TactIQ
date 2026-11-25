"""The example from https://soccerdata.readthedocs.io/en/latest/, unchanged except for prints.

Run:  uv run python scripts/try_soccerdata.py
"""

import soccerdata as sd

# Create a scraper class instance for the 2020/21 Premier League
fbref = sd.FBref("ENG-Premier League", "2021")

try:
    # Fetch data
    games = fbref.read_schedule()
    print("schedule:", games.shape)
    print(games.head())

    team_season_stats = fbref.read_team_season_stats(stat_type="passing")
    print("\nteam passing:", team_season_stats.shape)
    print(team_season_stats.head())

    player_season_stats = fbref.read_player_season_stats(stat_type="standard")
    print("\nplayer standard:", player_season_stats.shape)
    print(player_season_stats.head())
except Exception as exc:  # noqa: BLE001 - try-out script: show what failed
    print(f"\nFAILED: {type(exc).__name__}: {exc}")
