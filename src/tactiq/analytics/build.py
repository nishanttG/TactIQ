"""data/processed -> data/features (docs/design/02-analytics.md)."""

import logging
import time
from pathlib import Path

import pandas as pd

from tactiq.analytics import percentiles, positions, similarity
from tactiq.analytics.metrics import METRICS, add_inputs
from tactiq.core.config import AppConfig, IngestConfig
from tactiq.core.errors import SourceError
from tactiq.core.seasons import parse_season

log = logging.getLogger(__name__)


def _read(processed: Path, name: str) -> pd.DataFrame:
    path = processed / f"{name}.parquet"
    if not path.exists():
        raise SourceError(f"{path} not found. Run `make data` first.")
    return pd.read_parquet(path)


def value_on(valuations: pd.DataFrame, keys: pd.DataFrame, when: pd.Series) -> pd.Series:
    """Latest market value on or before `when` (within 12 months) for each row of `keys`."""
    query = keys[["player_id"]].assign(
        when=pd.to_datetime(when.to_numpy()).astype("datetime64[ns]"), _row=range(len(keys))
    )
    vals = (
        valuations[["player_id", "date", "market_value_in_eur"]]
        .assign(date=lambda d: d["date"].astype("datetime64[ns]"))
        .sort_values("date")
    )
    merged = pd.merge_asof(
        query.sort_values("when"),
        vals,
        left_on="when",
        right_on="date",
        by="player_id",
        tolerance=pd.to_timedelta(365, unit="D"),  # pd.Timedelta(...) warns on numpy 2.x
        direction="backward",
    )
    return merged.set_index("_row").sort_index()["market_value_in_eur"]


def player_season_features(processed: Path) -> pd.DataFrame:
    seasons = _read(processed, "player_seasons")
    players = _read(processed, "players")
    teams = _read(processed, "teams")
    valuations = _read(processed, "valuations")

    df = positions.assign(add_inputs(seasons))
    for metric in METRICS:
        df[metric.name] = metric.compute(df)

    start_year = df["season"].map(parse_season)
    season_start = pd.to_datetime(start_year.astype(str) + "-08-01")
    season_end = pd.to_datetime((start_year + 1).astype(str) + "-06-30")

    clubs = teams.groupby(["league", "season"]).size().rename("clubs").reset_index()
    df = df.merge(clubs, on=["league", "season"], how="left")
    df["minutes_share"] = (df["minutes"] / ((df["clubs"] - 1) * 2 * 90) * 100).round(1)

    people = players.set_index("player_id")
    df["name"] = df["player_id"].map(people["name"])
    df["date_of_birth"] = df["player_id"].map(people["date_of_birth"])
    df["age"] = ((season_start - df["date_of_birth"]).dt.days / 365.25).round(1)
    for col in ("foot", "height_in_cm", "country_of_citizenship"):
        df[col] = df["player_id"].map(people[col])
    df["value_start_eur"] = value_on(valuations, df, season_start).to_numpy()
    df["value_end_eur"] = value_on(valuations, df, season_end).to_numpy()
    return df.drop(columns="clubs")


def run(ingest: IngestConfig, app: AppConfig) -> dict[str, int]:
    paths = ingest.paths.resolved()
    paths.features.mkdir(parents=True, exist_ok=True)
    t0 = time.monotonic()

    features = player_season_features(paths.processed)
    features.to_parquet(paths.features / "player_season_features.parquet", index=False)

    pct = percentiles.build(features, app.analytics.min_minutes_for_percentiles)
    pct.to_parquet(paths.features / "percentiles.parquet", index=False)

    similar = similarity.build(pct, features[["player_id", "season", "role"]])
    similar.to_parquet(paths.features / "similar_players.parquet", index=False)

    counts = {
        "player_season_features": len(features),
        "percentiles": len(pct),
        "similar_players": len(similar),
    }
    log.info("features built in %.1fs: %s", time.monotonic() - t0, counts)
    return counts
