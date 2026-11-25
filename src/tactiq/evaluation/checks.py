"""Exact, automatic checks of one report against its labels and the data (ADR 004).

Every check recomputes from the feature tables directly, independently of the pipeline code
that produced the report, so a pipeline bug cannot also hide itself here.
"""

import math
import re
from dataclasses import dataclass, field
from typing import Any

import pandas as pd

from tactiq.analytics.metrics import BY_NAME
from tactiq.analytics.positions import COMPATIBLE_ROLES
from tactiq.pipeline.render import render_fact
from tactiq.pipeline.schemas import Report

NUMBER = re.compile(r"€?\d+(?:[.,]\d+)*(?:\.\d+)?(?:%|M|K)?")
# Not numbers to check: season labels, formations and the "per 90" in metric names.
SEASON = re.compile(r"\b(?:19|20)\d{2}-\d{2}\b|\b\d(?:-\d){2,3}\b|\bper 90\b", re.IGNORECASE)
ROLE_NAMES = {
    "goalkeeper": "GK",
    "centre-back": "CB",
    "full-back": "FB",
    "defensive midfielder": "DM",
    "central midfielder": "CM",
    "attacking midfielder": "AM",
    "winger": "W",
    "striker": "ST",
}


@dataclass
class Tables:
    features: pd.DataFrame
    percentiles: pd.DataFrame

    def ids_for(self, name: str) -> set[int]:
        return set(self.features.loc[self.features["name"] == name, "player_id"])

    def row(self, player_id: int, season: str) -> pd.Series | None:
        f = self.features
        rows = f[(f["player_id"] == player_id) & (f["season"] == season)]
        return rows.iloc[0] if len(rows) else None


@dataclass
class Result:
    checks: dict[str, float | None] = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


def _filter(f: pd.DataFrame, s: dict[str, Any]) -> pd.DataFrame:
    f = f[(f["season"] == s["season"]) & (f["minutes"] >= s.get("min_minutes", 900))]
    if s.get("roles"):
        f = f[f["role"].isin(s["roles"])]
    if s.get("leagues"):
        f = f[f["league"].isin(s["leagues"])]
    if s.get("max_age") is not None:
        f = f[f["age"] < s["max_age"] + 1]
    if s.get("max_value_eur") is not None:
        f = f[f["value_end_eur"].fillna(f["value_start_eur"]) <= s["max_value_eur"]]
    return f


def check(report: Report, expect: dict[str, Any], t: Tables) -> Result:
    r = Result()
    refused = report.refusal is not None
    must_refuse = expect["intent"] == "refusal"
    r.checks["refusal_correct"] = float(refused == must_refuse)
    r.checks["intent_correct"] = float(
        refused if must_refuse else (not refused and report.intent == expect["intent"])
    )
    if refused or must_refuse:
        if refused != must_refuse:
            r.notes.append(f"refusal mismatch: {report.refusal!r}")
        return r

    if expect["intent"] in ("scout_report", "comparison"):
        _check_entities(report, expect, t, r)
    if expect["intent"] == "screen":
        _check_screen(report, expect, t, r)
    _check_numbers(report, t, r)
    return r


def _check_entities(report: Report, expect: dict[str, Any], t: Tables, r: Result) -> None:
    want = [(t.ids_for(n), s) for n, s in zip(expect["players"], expect["seasons"], strict=True)]
    got = [(p.player_id, p.season) for p in report.players]
    players_ok = len(got) == len(want) and all(any(pid in ids for pid, _ in got) for ids, _ in want)
    seasons_ok = players_ok and all(
        any(pid in ids and season == s for pid, season in got) for ids, s in want
    )
    r.checks["entity_correct"] = float(players_ok)
    r.checks["season_correct"] = float(seasons_ok)
    if not seasons_ok:
        r.notes.append(f"resolved {[(p.name, p.season) for p in report.players]}")


def _check_screen(report: Report, expect: dict[str, Any], t: Tables, r: Result) -> None:
    spec = expect["screen"]
    allowed = _filter(t.features, spec)
    rows = report.table
    names_ok = [bool((allowed["name"] == row.get("player")).any()) for row in rows]
    r.checks["screen_filters_respected"] = (sum(names_ok) / len(rows)) if rows else 0.0
    if not all(names_ok):
        r.notes.append(
            "rows outside filters: "
            f"{[row.get('player') for row, ok in zip(rows, names_ok, strict=True) if not ok]}"
        )
    if "metric" in spec:
        ranked = allowed.dropna(subset=[spec["metric"]]).sort_values(
            spec["metric"], ascending=spec.get("ascending", False)
        )
        expected_top = ranked["name"].iloc[0] if len(ranked) else None
        got_top = rows[0].get("player") if rows else None
        r.checks["screen_top1_correct"] = float(got_top == expected_top)
        if got_top != expected_top:
            r.notes.append(f"top-1 {got_top!r}, expected {expected_top!r}")
    if expect.get("similar_to"):
        target_ok = bool(report.players) and report.players[0].player_id in t.ids_for(
            expect["similar_to"]
        )
        r.checks["entity_correct"] = float(target_ok)
        if target_ok:
            target = t.row(report.players[0].player_id, report.players[0].season)
            compatible = COMPATIBLE_ROLES.get(
                str(target["role"]) if target is not None else "", frozenset()
            )
            roles_ok = [ROLE_NAMES.get(str(row.get("role")), "") in compatible for row in rows]
            r.checks["similar_roles_compatible"] = (sum(roles_ok) / len(rows)) if rows else 0.0


def _check_numbers(report: Report, t: Tables, r: Result) -> None:
    """(a) every number in the text is a rendered fact; (b) every metric fact matches the data."""
    rendered = [render_fact(f) for f in report.facts]
    texts = [
        report.headline,
        report.summary,
        *report.strengths,
        *report.concerns,
        report.playing_style,
    ]
    numbers = [n for text in texts for n in NUMBER.findall(SEASON.sub("", text))]
    backed = [any(n in rf for rf in rendered) for n in numbers]
    r.checks["numbers_backed_by_facts"] = (sum(backed) / len(backed)) if backed else None
    if not all(backed):
        r.notes.append(
            f"unbacked numbers: {[n for n, ok in zip(numbers, backed, strict=True) if not ok]}"
        )

    slots = {p.slot: p for p in report.players}
    checked = correct = 0
    for fact in report.facts:
        slot, _, key = fact.id.partition(".")
        player = slots.get(slot)
        metric = key.removesuffix(".pct")
        if player is None or metric not in BY_NAME:
            continue
        row = t.row(player.player_id, player.season)
        if row is None:
            continue
        if key.endswith(".pct"):
            p = t.percentiles
            hit = p[
                (p["player_id"] == player.player_id)
                & (p["season"] == player.season)
                & (p["metric"] == metric)
            ]
            truth = set(hit["percentile"].round(6))
            ok = round(float(fact.value), 6) in truth
        else:
            truth_v = row.get(metric)
            ok = (
                truth_v is not None
                and not (isinstance(truth_v, float) and math.isnan(truth_v))
                and math.isclose(float(fact.value), float(truth_v), rel_tol=1e-9, abs_tol=1e-9)
            )
        checked += 1
        correct += ok
    r.checks["facts_match_data"] = (correct / checked) if checked else None
    if checked and correct < checked:
        r.notes.append(f"{checked - correct} of {checked} metric facts differ from the data")
