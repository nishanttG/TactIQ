"""Metric registry: every derived stat is declared once (docs/design/02-analytics.md §2)."""

from dataclasses import dataclass
from typing import Literal

import numpy as np
import pandas as pd

Group = Literal["GK", "DF", "MF", "FW"]
OUTFIELD: tuple[Group, ...] = ("DF", "MF", "FW")


@dataclass(frozen=True)
class Metric:
    name: str
    label: str
    kind: Literal["per90", "ratio"]
    numerator: str
    denominator: str
    groups: tuple[Group, ...]
    higher_is_better: bool | None
    unit: Literal["per90", "pct"]
    min_denominator: float = 0.0

    def compute(self, df: pd.DataFrame) -> pd.Series:
        num = df[self.numerator].astype("float64")
        den = df[self.denominator].astype("float64")
        value = num / (den / 90.0) if self.kind == "per90" else num / den * 100.0
        valid = den.notna() & (den > 0) & (den >= self.min_denominator)
        return value.where(valid, np.nan)


def _p90(
    name: str,
    label: str,
    numerator: str,
    hib: bool | None = True,
    groups: tuple[Group, ...] = OUTFIELD,
    minutes: str = "minutes",
) -> Metric:
    return Metric(name, label, "per90", numerator, minutes, groups, hib, "per90")


def _pct(
    name: str,
    label: str,
    numerator: str,
    denominator: str,
    min_den: float,
    hib: bool | None = True,
    groups: tuple[Group, ...] = OUTFIELD,
) -> Metric:
    return Metric(name, label, "ratio", numerator, denominator, groups, hib, "pct", min_den)


METRICS: tuple[Metric, ...] = (
    # Scoring and creating
    _p90("goals_p90", "Goals per 90", "goals"),
    _p90("npg_p90", "Non-penalty goals per 90", "np_goals"),
    _p90("assists_p90", "Assists per 90", "assists"),
    _p90("ga_p90", "Goals + assists per 90", "goals_assists"),
    _p90("npga_p90", "Non-penalty goals + assists per 90", "np_goals_assists"),
    _p90("shots_p90", "Shots per 90", "shots"),
    _p90("sot_p90", "Shots on target per 90", "shots_on_target"),
    _pct("shot_accuracy", "Shots on target %", "shots_on_target", "shots", 10),
    _pct("np_conversion", "Non-penalty goals per non-penalty shot %", "np_goals", "np_shots", 10),
    _p90("crosses_p90", "Crosses per 90", "crosses"),
    _p90("fouled_p90", "Fouls drawn per 90", "fouled"),
    _p90("offsides_p90", "Offsides per 90", "offsides", hib=None),
    # Defending
    _p90("interceptions_p90", "Interceptions per 90", "interceptions"),
    _p90("tackles_won_p90", "Tackles won per 90", "tackles_won"),
    _p90("def_actions_p90", "Tackles won + interceptions per 90", "def_actions"),
    # Discipline
    _p90("fouls_p90", "Fouls committed per 90", "fouls", hib=False),
    _p90("cards_p90", "Cards per 90", "cards", hib=False),
    # Goalkeeping
    # FBref's definition: (shots on target faced - goals conceded) / shots on target faced.
    _pct("save_pct", "Save %", "gk_sota_saved", "gk_shots_on_target_against", 30, groups=("GK",)),
    _p90(
        "goals_against_p90",
        "Goals conceded per 90",
        "gk_goals_against",
        hib=False,
        groups=("GK",),
        minutes="gk_minutes",
    ),
    _p90(
        "sota_p90",
        "Shots on target faced per 90",
        "gk_shots_on_target_against",
        hib=None,
        groups=("GK",),
        minutes="gk_minutes",
    ),
    _pct("clean_sheet_pct", "Clean sheet %", "gk_clean_sheets", "gk_games", 10, groups=("GK",)),
    _pct("pen_save_pct", "Penalties saved %", "gk_pens_saved", "gk_pens_att", 3, groups=("GK",)),
)
BY_NAME = {m.name: m for m in METRICS}

# Metrics that describe playing style, used for similarity (docs/design/02-analytics.md §5).
SIMILARITY_METRICS: dict[Group, tuple[str, ...]] = {
    "GK": ("save_pct", "goals_against_p90", "sota_p90", "clean_sheet_pct"),
    **dict.fromkeys(
        OUTFIELD,
        (
            "npg_p90",
            "assists_p90",
            "shots_p90",
            "shot_accuracy",
            "crosses_p90",
            "interceptions_p90",
            "tackles_won_p90",
            "fouls_p90",
            "fouled_p90",
            "offsides_p90",
        ),
    ),
}


def add_inputs(df: pd.DataFrame) -> pd.DataFrame:
    """Derived count columns the metrics refer to."""
    pens = df["pens_made"].fillna(0)
    return df.assign(
        np_goals=df["goals"] - pens,
        np_shots=df["shots"] - df["pens_att"].fillna(0),
        goals_assists=df["goals"] + df["assists"],
        np_goals_assists=df["goals"] - pens + df["assists"],
        def_actions=df["interceptions"] + df["tackles_won"],
        cards=df["cards_yellow"].fillna(0) + df["cards_red"].fillna(0),
        gk_sota_saved=df["gk_shots_on_target_against"] - df["gk_goals_against"],
    )
