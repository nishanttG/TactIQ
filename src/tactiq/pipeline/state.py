"""The LangGraph state, fully declared (ADR 006)."""

from typing import Any, TypedDict

from tactiq.pipeline.schemas import EvidenceItem, Fact, QueryPlan, ResolvedPlayer, WriterOutput


class State(TypedDict, total=False):
    question: str
    plan: QueryPlan
    players: list[ResolvedPlayer]
    seasons: list[str]
    hint_roles: list[str]
    hint_similar: bool
    hint_similar_name: str | None
    screen_season: str
    facts: dict[str, Fact]
    passages: list[EvidenceItem]
    table: list[dict[str, Any]]
    coverage_note: str | None
    position_group: str | None
    draft: WriterOutput
    errors: list[str]
    attempts: int
    warnings: list[str]
    refusal: str | None
