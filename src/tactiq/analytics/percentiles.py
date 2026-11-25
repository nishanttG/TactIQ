"""Percentiles within season and pool (docs/design/02-analytics.md §5).

Two pools per player-season: `role` (e.g. among centre-backs) and `position_group` (among all
defenders). Role pools are more meaningful; group pools are larger and cover players without a
role.
"""

import numpy as np
import pandas as pd

from tactiq.analytics.metrics import METRICS

POOL_TYPES = ("role", "position_group")


def percentile_against(pool: np.ndarray, values: np.ndarray) -> np.ndarray:
    """Share of `pool` below each value plus half of ties, on a 0-100 scale. NaN stays NaN."""
    pool = np.sort(pool[~np.isnan(pool)])
    out = np.full(values.shape, np.nan)
    if pool.size == 0:
        return out
    ok = ~np.isnan(values)
    below = np.searchsorted(pool, values[ok], side="left")
    at_or_below = np.searchsorted(pool, values[ok], side="right")
    out[ok] = (below + (at_or_below - below) / 2) / pool.size * 100
    return out


def build(features: pd.DataFrame, min_minutes: int) -> pd.DataFrame:
    """Long table, one row per player-season x pool type x metric.

    Columns: player_id, season, pool_type, pool, position_group, metric, value, percentile,
    pool_size, in_pool.
    """
    frames = []
    in_pool = features["minutes"].fillna(0) >= min_minutes
    for pool_type in POOL_TYPES:
        for (season, pool_name), rows in features.dropna(subset=[pool_type]).groupby(
            ["season", pool_type]
        ):
            group = rows["position_group"].iloc[0]
            pool_mask = in_pool.loc[rows.index].to_numpy()
            for metric in METRICS:
                if group not in metric.groups:
                    continue
                values = rows[metric.name].to_numpy(dtype="float64")
                pool = values[pool_mask]
                frames.append(
                    pd.DataFrame(
                        {
                            "player_id": rows["player_id"].to_numpy(),
                            "season": season,
                            "pool_type": pool_type,
                            "pool": pool_name,
                            "position_group": group,
                            "metric": metric.name,
                            "value": values,
                            "percentile": percentile_against(pool, values),
                            "pool_size": int((~np.isnan(pool)).sum()),
                            "in_pool": pool_mask,
                        }
                    )
                )
    out = pd.concat(frames, ignore_index=True)
    return out.dropna(subset=["value"]).reset_index(drop=True)
