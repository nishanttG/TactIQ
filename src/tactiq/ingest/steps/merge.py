"""FBref stats + Transfermarkt identity -> player_team_seasons and player_seasons."""

import pandas as pd

from tactiq.ingest.context import Context
from tactiq.ingest.sources.fbref import STAT_COLUMNS

KEYS = ["player_id", "team_id", "season"]


def run(ctx: Context) -> None:
    fb = ctx.tables["fbref_player_team_seasons"]
    xref = ctx.tables["player_xref"].dropna(subset=["player_id"])
    squads = ctx.tables["player_team_seasons_tm"]

    stat_cols = [c for t in ctx.cfg.sources["fbref"].tables for c in STAT_COLUMNS[t]]
    pts = fb[
        [
            "fbref_id",
            "fbref_team_id",
            "season",
            "league",
            "squad",
            "position",
            "birth_year",
            *stat_cols,
        ]
    ].merge(
        xref[["fbref_id", "fbref_team_id", "season", "player_id", "team_id", "method"]],
        on=["fbref_id", "fbref_team_id", "season"],
    )
    pts = pts.rename(columns={"position": "fbref_position", "method": "match_method"})
    pts["player_id"] = pts["player_id"].astype("int64")
    pts["team_id"] = pts["team_id"].astype("int64")
    pts["minutes"] = (pts["minutes_90s"] * 90).round().astype("Int64")
    pts = pts.merge(
        squads[[*KEYS, "matchday_squads", "starts", "main_position"]],
        on=KEYS,
        how="left",
        validate="one_to_one",
    )
    pts = pts.drop(columns="fbref_team_id").sort_values(["league", "season", "squad", "player_id"])
    ctx.write("player_team_seasons", pts.reset_index(drop=True))
    ctx.write("player_seasons", _player_seasons(pts, stat_cols))


def _player_seasons(pts: pd.DataFrame, stat_cols: list[str]) -> pd.DataFrame:
    """Sum counts across clubs; league and position from the club with most minutes."""
    keys = ["player_id", "season"]
    counts = [*stat_cols, "minutes", "matchday_squads", "starts"]
    sums = pts.groupby(keys)[counts].sum(min_count=1)
    top = pts.sort_values("minutes", ascending=False).drop_duplicates(keys).set_index(keys)
    for col in ("league", "main_position", "fbref_position", "fbref_id"):
        sums[col] = top[col]
    sums["team_ids"] = pts.groupby(keys)["team_id"].agg(lambda s: sorted(s.tolist()))
    sums["n_teams"] = sums["team_ids"].str.len()
    return sums.reset_index()
