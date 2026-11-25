import numpy as np
import pandas as pd
import pytest

from tactiq.analytics import positions, similarity
from tactiq.analytics.build import value_on
from tactiq.analytics.metrics import BY_NAME, add_inputs
from tactiq.analytics.percentiles import percentile_against


def _row(**overrides: float) -> pd.DataFrame:
    base = {
        "minutes": 1800.0,
        "goals": 10.0,
        "pens_made": 2.0,
        "pens_att": 3.0,
        "assists": 5.0,
        "shots": 50.0,
        "shots_on_target": 20.0,
        "interceptions": 10.0,
        "tackles_won": 20.0,
        "cards_yellow": 4.0,
        "cards_red": 1.0,
        "gk_shots_on_target_against": 100.0,
        "gk_goals_against": 30.0,
    }
    return add_inputs(pd.DataFrame([{**base, **overrides}]))


def test_per90_and_ratio_metrics() -> None:
    df = _row()
    assert BY_NAME["goals_p90"].compute(df).iloc[0] == pytest.approx(0.5)
    assert BY_NAME["npg_p90"].compute(df).iloc[0] == pytest.approx(0.4)
    assert BY_NAME["shot_accuracy"].compute(df).iloc[0] == pytest.approx(40.0)
    assert BY_NAME["np_conversion"].compute(df).iloc[0] == pytest.approx(8 / 47 * 100)
    assert BY_NAME["def_actions_p90"].compute(df).iloc[0] == pytest.approx(1.5)
    assert BY_NAME["cards_p90"].compute(df).iloc[0] == pytest.approx(0.25)


def test_save_pct_uses_fbref_definition() -> None:
    assert BY_NAME["save_pct"].compute(_row()).iloc[0] == pytest.approx(70.0)


def test_ratio_below_min_denominator_is_missing() -> None:
    df = _row(shots=5.0, shots_on_target=3.0)
    assert np.isnan(BY_NAME["shot_accuracy"].compute(df).iloc[0])


def test_zero_minutes_is_missing_not_infinite() -> None:
    assert np.isnan(BY_NAME["goals_p90"].compute(_row(minutes=0.0)).iloc[0])


def test_percentile_with_ties_and_nan() -> None:
    pool = np.array([1.0, 2.0, 2.0, 3.0, np.nan])
    out = percentile_against(pool, np.array([0.0, 2.0, 3.0, 9.0, np.nan]))
    assert out[:4].tolist() == [0.0, 50.0, 87.5, 100.0]
    assert np.isnan(out[4])


@pytest.mark.parametrize(
    ("tm", "fb", "role", "group"),
    [
        ("Centre-Back", "DF", "CB", "DF"),
        ("Defensive Midfield", "MF", "DM", "MF"),
        ("Right Winger", "FW,MF", "W", "FW"),
        (None, "MF,FW", None, "MF"),
    ],
)
def test_roles(tm: str | None, fb: str, role: str | None, group: str) -> None:
    out = positions.assign(pd.DataFrame({"main_position": [tm], "fbref_position": [fb]}))
    assert out["role"].iloc[0] == role
    assert out["position_group"].iloc[0] == group


def test_value_on_picks_latest_before_date_within_a_year() -> None:
    vals = pd.DataFrame(
        {
            "player_id": [1, 1, 1, 2],
            "date": pd.to_datetime(["2023-01-01", "2024-06-01", "2024-09-01", "2020-01-01"]),
            "market_value_in_eur": [10, 20, 30, 99],
        }
    )
    keys = pd.DataFrame({"player_id": [1, 2]})
    out = value_on(vals, keys, pd.Series(pd.to_datetime(["2024-08-01", "2024-08-01"])))
    assert out.iloc[0] == 20
    assert np.isnan(out.iloc[1])  # older than 12 months


def test_similarity_respects_roles_and_ranks_closest_first() -> None:
    metrics = ["npg_p90", "assists_p90", "shots_p90"]
    rows = []
    profiles = {1: [90, 90, 90], 2: [88, 91, 89], 3: [10, 10, 10], 4: [90, 90, 90]}
    for pid, values in profiles.items():
        rows += [
            {
                "player_id": pid,
                "season": "2024-25",
                "pool_type": "position_group",
                "position_group": "FW",
                "metric": m,
                "percentile": v,
                "in_pool": True,
            }
            for m, v in zip(metrics, values, strict=True)
        ]
    roles = pd.DataFrame(
        {"player_id": [1, 2, 3, 4], "season": "2024-25", "role": ["ST", "ST", "ST", "CB"]}
    )
    out = similarity.build(pd.DataFrame(rows), roles)
    top = out[out["player_id"] == 1].sort_values("rank")
    assert top["similar_player_id"].tolist() == [2, 3]  # 4 is a centre-back: never offered
