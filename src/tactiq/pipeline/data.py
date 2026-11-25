"""Read-only access to the feature tables for the pipeline (loaded once per process)."""

from dataclasses import dataclass
from functools import cache

import pandas as pd

from tactiq.core.config import load_ingest_config
from tactiq.core.errors import SourceError
from tactiq.ingest.text import normalize


@dataclass(frozen=True)
class Store:
    features: pd.DataFrame  # player_season_features
    percentiles: pd.DataFrame
    teams: pd.DataFrame
    people: pd.DataFrame  # one row per player: player_id, name, norm, minutes_total, birth_year
    seasons: tuple[str, ...]

    def row(self, player_id: int, season: str) -> pd.Series:
        rows = self.features[
            (self.features["player_id"] == player_id) & (self.features["season"] == season)
        ]
        return rows.iloc[0]

    def player_seasons(self, player_id: int) -> list[str]:
        f = self.features
        return sorted(f.loc[(f["player_id"] == player_id) & (f["minutes"] > 0), "season"])

    def team_names(self, team_ids: list[int], season: str) -> list[str]:
        t = self.teams[(self.teams["season"] == season) & self.teams["team_id"].isin(team_ids)]
        return t["name"].tolist()


@cache
def store() -> Store:
    paths = load_ingest_config().paths.resolved()
    try:
        features = pd.read_parquet(paths.features / "player_season_features.parquet")
        percentiles = pd.read_parquet(paths.features / "percentiles.parquet")
        teams = pd.read_parquet(paths.processed / "teams.parquet")
    except FileNotFoundError as exc:
        raise SourceError(f"{exc.filename} is missing. Run `make data features` first.") from exc
    people = (
        features.groupby("player_id")
        .agg(
            name=("name", "first"),
            minutes_total=("minutes", "sum"),
            birth=("date_of_birth", "first"),
        )
        .reset_index()
        .dropna(subset=["name"])
    )
    people["norm"] = people["name"].map(normalize)
    people["birth_year"] = people["birth"].dt.year
    seasons = tuple(sorted(features["season"].unique()))
    return Store(features, percentiles, teams, people, seasons)
