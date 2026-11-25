"""Transfermarkt -> who players are and what they are worth.

FBref supplies all performance stats. Transfermarkt supplies player profiles, market values,
clubs, and lineups (squad membership and detailed position per match).
"""

import logging

import pandas as pd

from tactiq.core.seasons import season_label
from tactiq.ingest.context import Context
from tactiq.ingest.sources import transfermarkt as tm

log = logging.getLogger(__name__)

PLAYER_COLUMNS = [
    "player_id",
    "name",
    "first_name",
    "last_name",
    "date_of_birth",
    "country_of_citizenship",
    "country_of_birth",
    "position",
    "sub_position",
    "foot",
    "height_in_cm",
    "contract_expiration_date",
    "current_club_id",
    "current_club_name",
    "market_value_in_eur",
    "highest_market_value_in_eur",
]


def run(ctx: Context) -> None:
    raw = ctx.paths.raw
    games = _games(ctx)
    teams = _teams(games, tm.read(raw, "clubs", ["club_id", "name"]))
    ctx.write("teams", teams)

    lineups = tm.read(raw, "game_lineups", ["game_id", "player_id", "club_id", "type", "position"])
    lineups = (
        lineups[lineups["game_id"].isin(set(games["game_id"]))]
        .drop_duplicates(["game_id", "player_id"])
        .rename(columns={"club_id": "team_id"})
        .merge(games[["game_id", "league", "season"]], on="game_id")
    )
    squads = _squad_seasons(lineups)
    ctx.write("player_team_seasons_tm", squads)

    player_ids = set(squads["player_id"])
    players = tm.read(raw, "players", PLAYER_COLUMNS)
    players = players[players["player_id"].isin(player_ids) & players["name"].notna()].assign(
        date_of_birth=lambda d: pd.to_datetime(d["date_of_birth"], errors="coerce"),
        contract_expiration_date=lambda d: pd.to_datetime(
            d["contract_expiration_date"], errors="coerce"
        ),
    )
    ctx.write("players", players.sort_values("player_id").reset_index(drop=True))

    valuations = tm.read(
        raw, "player_valuations", ["player_id", "date", "market_value_in_eur", "current_club_id"]
    )
    valuations = valuations[valuations["player_id"].isin(player_ids)].assign(
        date=lambda d: pd.to_datetime(d["date"])
    )
    ctx.write("valuations", valuations.sort_values(["player_id", "date"]).reset_index(drop=True))
    log.info(
        "transfermarkt: %d clubs, %d players, %d squad-seasons, %d valuations",
        teams["team_id"].nunique(),
        len(players),
        len(squads),
        len(valuations),
    )


def _games(ctx: Context) -> pd.DataFrame:
    """League matches in scope; used only to scope clubs and lineups."""
    comps = ctx.tm_competitions
    games = tm.read(
        ctx.paths.raw,
        "games",
        [
            "game_id",
            "competition_id",
            "season",
            "home_club_id",
            "away_club_id",
            "home_club_name",
            "away_club_name",
        ],
    )
    games = games[games["competition_id"].isin(comps) & games["season"].isin(ctx.season_years)]
    return games.assign(
        league=games["competition_id"].map(comps), season=games["season"].map(season_label)
    ).drop(columns="competition_id")


def _teams(games: pd.DataFrame, clubs: pd.DataFrame) -> pd.DataFrame:
    """One row per club x league x season, named as in that season's games."""
    sides = [
        games[["league", "season", f"{side}_club_id", f"{side}_club_name"]].set_axis(
            ["league", "season", "team_id", "name"], axis=1
        )
        for side in ("home", "away")
    ]
    teams = pd.concat(sides).dropna(subset=["team_id"])
    teams = teams.drop_duplicates(["league", "season", "team_id"])
    teams["name"] = teams["name"].fillna(teams["team_id"].map(clubs.set_index("club_id")["name"]))
    teams["team_id"] = teams["team_id"].astype("int64")
    return teams.sort_values(["league", "season", "name"]).reset_index(drop=True)


def _squad_seasons(lineups: pd.DataFrame) -> pd.DataFrame:
    """One row per player x club x season: matchday squads, starts, most common position."""
    keys = ["player_id", "team_id", "league", "season"]
    lineups = lineups.assign(started=lineups["type"].eq("starting_lineup"))
    squads = lineups.groupby(keys).agg(
        matchday_squads=("game_id", "count"), starts=("started", "sum")
    )
    # Position: most frequent among starts; players who never started use all squad entries.
    pos_source = lineups[lineups["started"]]
    pos_source = pd.concat(
        [pos_source, lineups[~lineups.set_index(keys).index.isin(pos_source.set_index(keys).index)]]
    )
    squads["main_position"] = (
        pos_source.dropna(subset=["position"])
        .groupby(keys)["position"]
        .agg(lambda s: s.value_counts().index[0])
    )
    squads = squads.reset_index()
    squads["starts"] = squads["starts"].astype("int64")
    return squads.sort_values(keys).reset_index(drop=True)
