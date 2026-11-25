"""Data contracts for the query pipeline (docs/design/03-query-pipeline.md §4)."""

from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


def plain(value: Any) -> Any:
    """numpy/pandas scalars -> Python builtins, so reports serialize to JSON."""
    if isinstance(value, dict):
        return {k: plain(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [plain(v) for v in value]
    item = getattr(value, "item", None)  # numpy scalars and 0-d arrays
    return item() if callable(item) and not isinstance(value, str | bytes) else value


Intent = Literal["scout_report", "comparison", "screen", "unsupported"]
Unit = Literal[
    "per90", "pct", "percentile", "eur", "count", "years", "minutes", "cm", "text", "similarity"
]


class ScreenSpec(BaseModel):
    """Filters for open-ended search questions. All optional."""

    roles: list[Literal["GK", "CB", "FB", "DM", "CM", "AM", "W", "ST"]] = Field(
        default_factory=list, description="Player roles to include; empty means any."
    )
    position_group: Literal["GK", "DF", "MF", "FW"] | None = Field(
        None, description="Broad group, if no specific roles were asked for."
    )
    leagues: list[Literal["ENG", "ESP", "GER", "ITA", "FRA"]] = Field(default_factory=list)
    min_age: int | None = None
    max_age: int | None = Field(None, description="'Under 23' means max_age 22.")
    max_value_eur: float | None = Field(None, description="'Under 40M' means 40000000.")
    min_minutes: int | None = Field(None, description="Minimum league minutes; default 900.")
    metric: str | None = Field(None, description="Metric name to sort by, from the list given.")
    ascending: bool = Field(False, description="True only for 'fewest'/'lowest' questions.")
    limit: int = Field(10, ge=1, le=25)
    similar_to: str | None = Field(None, description="Player name for 'similar to X'/'replace X'.")


class QueryPlan(BaseModel):
    """The router's reading of the question."""

    intent: Literal["scout_report", "comparison", "screen", "unsupported"]
    players: list[str] = Field(
        default_factory=list, description="Player names exactly as written in the question."
    )
    seasons: list[str] = Field(
        default_factory=list, description="Seasons as 'YYYY-YY', e.g. '2024-25'. Empty if none."
    )
    screen: ScreenSpec | None = None
    unsupported_reason: str | None = Field(
        None, description="For 'unsupported': what was asked that this assistant cannot answer."
    )


class Fact(BaseModel):
    id: str
    label: str
    value: Any
    unit: Unit
    pool: str | None = None
    pool_size: int | None = None
    season: str | None = None
    higher_is_better: bool | None = None

    _plain_value = field_validator("value", "pool_size", "higher_is_better", mode="before")(
        lambda v: plain(v)
    )


class WriterOutput(BaseModel):
    """What the writer LLM returns. Text may contain fact references like {f:p1.goals_p90}."""

    headline: str = Field(description="One line, at most 15 words.")
    summary: str = Field(description="Two to four sentences.")
    strengths: list[str] = Field(default_factory=list, description="Up to four short bullets.")
    concerns: list[str] = Field(default_factory=list, description="Up to three short bullets.")
    playing_style: str = Field(
        "",
        description="Only when evidence is given: 2-4 sentences on how the player plays, "
        "each citing evidence like [e1]. Empty otherwise.",
    )


class ResolvedPlayer(BaseModel):
    player_id: int
    name: str
    season: str
    slot: str  # "p1", "p2", ...


class EvidenceItem(BaseModel):
    id: str  # "e1"
    title: str | None
    url: str
    date: str
    excerpt: str
    score: float


class Report(BaseModel):
    intent: Intent
    question: str
    headline: str = ""
    summary: str = ""
    strengths: list[str] = Field(default_factory=list)
    concerns: list[str] = Field(default_factory=list)
    playing_style: str = ""
    evidence: list[EvidenceItem] = Field(default_factory=list)
    table: list[dict[str, Any]] = Field(default_factory=list)
    players: list[ResolvedPlayer] = Field(default_factory=list)
    facts: list[Fact] = Field(default_factory=list)
    coverage_note: str | None = None
    method_note: str | None = None
    warnings: list[str] = Field(default_factory=list)
    sources: list[str] = Field(default_factory=list)
    data_as_of: str | None = None
    refusal: str | None = None
    trace_id: str | None = None

    _plain_table = field_validator("table", mode="before")(lambda v: plain(v))
