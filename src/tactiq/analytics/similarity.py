"""Similar player-seasons (docs/design/02-analytics.md §5).

Vectors are position-group percentiles over the group's style metrics, so players in different
roles are on the same scale. Candidates are limited to compatible roles (a holding midfielder is
never offered a winger).
"""

import numpy as np
import pandas as pd

from tactiq.analytics.metrics import SIMILARITY_METRICS
from tactiq.analytics.positions import COMPATIBLE_ROLES


def build(percentiles: pd.DataFrame, roles: pd.DataFrame, top_n: int = 20) -> pd.DataFrame:
    """roles: player_id, season, role. Returns top matches per pool player-season."""
    pool = percentiles[percentiles["in_pool"] & (percentiles["pool_type"] == "position_group")]
    frames = []
    for group, metrics in SIMILARITY_METRICS.items():
        rows = pool[(pool["position_group"] == group) & pool["metric"].isin(metrics)]
        if rows.empty:
            continue
        wide = rows.pivot_table(
            index=["player_id", "season"], columns="metric", values="percentile"
        ).reindex(columns=list(metrics))
        keys = wide.index.to_frame(index=False).merge(roles, on=["player_id", "season"], how="left")

        vectors = (wide.fillna(50.0).to_numpy() - 50.0) / 50.0
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        unit = np.divide(vectors, norms, out=np.zeros_like(vectors), where=norms > 0)
        sims = unit @ unit.T

        players = keys["player_id"].to_numpy()
        role_arr = keys["role"].to_numpy()
        allowed = np.array(
            [
                [r2 in COMPATIBLE_ROLES.get(r1, frozenset({r1})) for r2 in role_arr]
                for r1 in role_arr
            ]
        )
        sims[~allowed | (players[:, None] == players[None, :])] = -np.inf

        seasons = keys["season"].to_numpy()
        for i in range(len(keys)):
            candidates = np.flatnonzero(np.isfinite(sims[i]))
            if candidates.size == 0:
                continue
            order = candidates[np.argsort(-sims[i, candidates])][:top_n]
            frames.append(
                pd.DataFrame(
                    {
                        "player_id": players[i],
                        "season": seasons[i],
                        "role": role_arr[i],
                        "rank": np.arange(1, len(order) + 1),
                        "similar_player_id": players[order],
                        "similar_season": seasons[order],
                        "similar_role": role_arr[order],
                        "similarity": sims[i, order].round(4),
                    }
                )
            )
    return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()
