"""Roles and position groups (docs/design/02-analytics.md §3)."""

import pandas as pd

# Transfermarkt lineup position -> role.
ROLE = {
    "Goalkeeper": "GK",
    "Centre-Back": "CB",
    "Left-Back": "FB",
    "Right-Back": "FB",
    "Defensive Midfield": "DM",
    "Central Midfield": "CM",
    "Left Midfield": "W",
    "Right Midfield": "W",
    "Attacking Midfield": "AM",
    "Left Winger": "W",
    "Right Winger": "W",
    "Centre-Forward": "ST",
    "Second Striker": "ST",
}
GROUP = {
    "GK": "GK",
    "CB": "DF",
    "FB": "DF",
    "DM": "MF",
    "CM": "MF",
    "AM": "MF",
    "W": "FW",
    "ST": "FW",
}
# FBref's broad position (first listed) when there is no lineup data.
FBREF_GROUP = {"GK": "GK", "DF": "DF", "MF": "MF", "FW": "FW"}


def role(tm_position: object) -> str | None:
    return ROLE.get(str(tm_position)) if isinstance(tm_position, str) else None


def assign(df: pd.DataFrame) -> pd.DataFrame:
    """Add `role` and `position_group` from main_position, falling back to fbref_position."""
    roles = df["main_position"].map(role)
    fallback = df["fbref_position"].fillna("").str.split(",").str[0].map(FBREF_GROUP)
    return df.assign(role=roles, position_group=roles.map(GROUP).fillna(fallback))


# Roles a player can sensibly be compared with or replaced by (similarity candidates).
COMPATIBLE_ROLES: dict[str, frozenset[str]] = {
    "GK": frozenset({"GK"}),
    "CB": frozenset({"CB"}),
    "FB": frozenset({"FB"}),
    "DM": frozenset({"DM", "CM"}),
    "CM": frozenset({"CM", "DM", "AM"}),
    "AM": frozenset({"AM", "CM", "W"}),
    "W": frozenset({"W", "AM", "ST"}),
    "ST": frozenset({"ST", "W"}),
}
