"""Request and response models of the HTTP API. The answer itself is `pipeline.schemas.Report`."""

from typing import Literal

from pydantic import BaseModel, Field


class AskRequest(BaseModel):
    question: str = Field(min_length=3, max_length=500, examples=["Haaland vs Mbappe 2024-25"])
    session_id: str | None = Field(None, max_length=64, description="Groups traces in Langfuse.")


class Health(BaseModel):
    status: Literal["ok", "degraded"]
    player_seasons: int | None = None
    detail: str | None = None


EXAMPLES = [
    "Scout report for Mohamed Salah 2024-25",
    "Scout report for Bukayo Saka 2022-23",
    "Haaland vs Mbappe 2024-25",
    "Compare Saliba and Gvardiol in 2024-25",
    "Centre-backs under 23 in Serie A with the most interceptions per 90 in 2024-25",
    "Find a replacement for Rodri under 26 and under 40M",
    "What was Haaland's xG in 2022-23?",
]
