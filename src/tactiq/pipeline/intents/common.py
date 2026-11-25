"""Facts about one player-season, shared by the intent handlers."""

import math
from functools import cache
from typing import Any, cast

import pandas as pd

from tactiq.analytics.metrics import BY_NAME, METRICS
from tactiq.core.config import load_ingest_config
from tactiq.pipeline.data import Store
from tactiq.pipeline.schemas import Fact

ROLE_LABEL = {
    "GK": "goalkeepers",
    "CB": "centre-backs",
    "FB": "full-backs",
    "DM": "defensive midfielders",
    "CM": "central midfielders",
    "AM": "attacking midfielders",
    "W": "wingers",
    "ST": "strikers",
}
ROLE_SINGULAR = {
    "GK": "goalkeeper",
    "CB": "centre-back",
    "FB": "full-back",
    "DM": "defensive midfielder",
    "CM": "central midfielder",
    "AM": "attacking midfielder",
    "W": "winger",
    "ST": "striker",
}
GROUP_LABEL = {"GK": "goalkeepers", "DF": "defenders", "MF": "midfielders", "FW": "forwards"}

COVERAGE = {
    "GK": "Goalkeeping covers shot-stopping and results only: no post-shot xG, distribution, "
    "claiming or sweeping data.",
    "DF": "Defending covers interceptions and tackles won only: no tackles attempted, blocks, "
    "clearances, aerial duels or passing data.",
    "MF": "No passing, progressive carries, dribbling or pressing data; midfield output is "
    "goals, assists, shots, interceptions and tackles won.",
    "FW": "No xG, dribbling or touch data; attacking output is goals, assists, shots and shot "
    "accuracy.",
}
SOURCES = ["FBref (stats)", "Transfermarkt (profiles, positions, market values)"]
METHOD_NOTE = (
    "Percentiles compare players in the same role and season with at least 900 league "
    "minutes. League matches only."
)


def _ok(value: Any) -> bool:
    return value is not None and not (isinstance(value, float) and math.isnan(value))


@cache
def _league_names() -> dict[str, str]:
    return {lg.code: lg.name for lg in load_ingest_config().leagues}


def league_name(code: str) -> str:
    """'ENG' -> 'Premier League', so the writer and the judge see the name people use."""
    return _league_names().get(code, code)


def metrics_for(group: str) -> list[str]:
    return [m.name for m in METRICS if group in m.groups]


def percentile_rows(store: Store, player_id: int, season: str) -> pd.DataFrame:
    """Role-pool percentiles, falling back to the position-group pool when a role is missing."""
    p = store.percentiles
    rows = p[(p["player_id"] == player_id) & (p["season"] == season)]
    role = rows[rows["pool_type"] == "role"]
    group = rows[rows["pool_type"] == "position_group"]
    return role if not role.empty else group


def player_facts(
    store: Store, slot: str, player_id: int, season: str, metric_names: list[str] | None = None
) -> dict[str, Fact]:
    row = store.row(player_id, season)
    facts: dict[str, Fact] = {}

    def add(key: str, label: str, value: Any, unit: str, **extra: Any) -> None:
        if _ok(value):
            fid = f"{slot}.{key}"
            facts[fid] = Fact(id=fid, label=label, value=value, unit=unit, season=season, **extra)

    name = str(row["name"])
    add("name", "Player", name, "text")
    add("season", "Season", season, "text")
    clubs = store.team_names(list(row["team_ids"]), season)
    add("club", "Club(s)", ", ".join(clubs) if clubs else None, "text")
    add("league", "League", league_name(str(row["league"])), "text")
    role = row["role"] if _ok(row["role"]) else None
    add("role", "Role", ROLE_SINGULAR.get(role) if role else None, "text")
    add("age", "Age at season start", row["age"], "years")
    add("foot", "Preferred foot", row["foot"], "text")
    add("height", "Height", row["height_in_cm"], "cm")
    add("minutes", "League minutes", row["minutes"], "minutes")
    add("starts", "League starts", row["starts"], "count")
    add("minutes_share", "Share of possible league minutes", row["minutes_share"], "pct")
    add("goals", "League goals", row["goals"], "count")
    add("assists", "League assists", row["assists"], "count")
    value = row["value_end_eur"] if _ok(row["value_end_eur"]) else row["value_start_eur"]
    add("value", "Market value (Transfermarkt)", value, "eur")

    group = str(row["position_group"])
    pct_rows = cast(
        list[dict[str, Any]], percentile_rows(store, player_id, season).to_dict("records")
    )
    pct = {str(r["metric"]): r for r in pct_rows}
    for metric in metric_names or metrics_for(group):
        m = BY_NAME[metric]
        add(metric, m.label, row.get(metric), m.unit, higher_is_better=m.higher_is_better)
        if metric in pct:
            prow = pct[metric]
            pool = str(prow["pool"])
            pool_label = ROLE_LABEL.get(pool) or GROUP_LABEL.get(pool, pool)
            note = "" if bool(prow["in_pool"]) else " (below 900 minutes: small sample)"
            add(
                f"{metric}.pct",
                f"{m.label}, percentile{note}",
                float(prow["percentile"]),
                "percentile",
                pool=pool_label,
                pool_size=int(prow["pool_size"]),
                higher_is_better=m.higher_is_better,
            )
    return facts
