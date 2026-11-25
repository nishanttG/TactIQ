"""End to end on the real feature tables with a fake LLM. Skipped if `make features` has not run."""

from collections.abc import Callable
from typing import Any

import pytest
from pydantic import BaseModel

from tactiq.core.config import load_ingest_config
from tactiq.pipeline.schemas import QueryPlan, ScreenSpec, WriterOutput

FEATURES = load_ingest_config().paths.resolved().features / "player_season_features.parquet"
pytestmark = pytest.mark.skipif(not FEATURES.exists(), reason="needs `make data features`")


def fake_llm(plan: QueryPlan, drafts: list[WriterOutput]) -> Callable[..., Any]:
    calls = iter(drafts)

    def structured(role: str, schema: type[BaseModel], messages: Any) -> BaseModel:
        return plan if role == "router" else next(calls)

    return structured


def run(
    monkeypatch: pytest.MonkeyPatch, question: str, plan: QueryPlan, drafts: list[WriterOutput]
) -> Any:
    from tactiq.pipeline import graph
    from tactiq.pipeline.nodes import plan as plan_node
    from tactiq.pipeline.nodes import write as write_node

    fake = fake_llm(plan, drafts)
    monkeypatch.setattr(plan_node, "structured", fake)
    monkeypatch.setattr(write_node, "structured", fake)
    return graph.answer(question)


def test_scout_report_renders_facts(monkeypatch: pytest.MonkeyPatch) -> None:
    draft = WriterOutput(
        headline="Salah in 2024-25",
        summary="He scored {f:p1.goals} league goals ({f:p1.npg_p90.pct}).",
    )
    report = run(
        monkeypatch,
        "Scout report for Mohamed Salah 2024-25",
        QueryPlan(intent="scout_report", players=["Mohamed Salah"]),
        [draft],
    )
    assert report.refusal is None
    assert report.summary.startswith("He scored 29 league goals (")
    assert "percentile among" in report.summary
    assert report.table and report.coverage_note


def test_number_written_by_llm_triggers_rewrite_then_drop(monkeypatch: pytest.MonkeyPatch) -> None:
    bad = WriterOutput(headline="Salah", summary="He scored 29 goals. A key player.")
    report = run(
        monkeypatch,
        "Scout report for Mohamed Salah 2024-25",
        QueryPlan(intent="scout_report", players=["Mohamed Salah"]),
        [bad, bad],
    )
    assert report.summary == "A key player."
    assert any("removed" in w for w in report.warnings)


def test_unknown_player_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    report = run(
        monkeypatch,
        "Scout report for Zzyzx Qwerty",
        QueryPlan(intent="scout_report", players=["Zzyzx Qwerty"]),
        [],
    )
    assert report.refusal and "No player matching" in report.refusal


def test_season_without_minutes_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    report = run(
        monkeypatch,
        "Scout report for Mohamed Salah 2020-21 and 2019-20",
        QueryPlan(intent="scout_report", players=["Mohamed Salah"]),
        [],
    )
    assert report.refusal and "2019-20" in report.refusal


def test_screen_respects_filters(monkeypatch: pytest.MonkeyPatch) -> None:
    plan = QueryPlan(
        intent="screen",
        screen=ScreenSpec(leagues=["ITA"], max_age=22, metric="interceptions_p90", limit=5),
    )
    draft = WriterOutput(headline="Top interceptors", summary="{f:r1.name} leads.")
    report = run(
        monkeypatch,
        "Centre-backs under 23 in Serie A with the most interceptions per 90 in 2024-25",
        plan,
        [draft],
    )
    assert len(report.table) == 5
    assert {row["role"] for row in report.table} == {"centre-back"}
    assert all(int(row["age"]) <= 22 for row in report.table)
    assert report.summary.endswith(" leads.") and report.summary.split()[0] != "{f:r1.name}"


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("Son", "Heung-min Son"),  # many names contain "son"; minutes decide
        ("Vinicius", "Vinicius Junior"),  # first-name match, not Carlos Vinícius
        ("Gabriel", "Gabriel"),  # exact full name counts double
        ("Kane", "Harry Kane"),
    ],
)
def test_name_resolution(query: str, expected: str) -> None:
    from tactiq.pipeline.data import store
    from tactiq.pipeline.resolve import resolve_player

    assert resolve_player(query, store()).name == expected


def test_common_surname_asks_which_player() -> None:
    from tactiq.core.errors import EntityNotFound
    from tactiq.pipeline.data import store
    from tactiq.pipeline.resolve import resolve_player

    with pytest.raises(EntityNotFound, match="several players"):
        resolve_player("Silva", store())
