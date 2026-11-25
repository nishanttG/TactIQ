"""API contract tests with the pipeline replaced (no LLM, no network)."""

from typing import Any

import pytest
from fastapi.testclient import TestClient

from tactiq.api.app import app
from tactiq.core.errors import ProviderError
from tactiq.pipeline import graph
from tactiq.pipeline.schemas import Report


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def test_ask_returns_report_and_request_id(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fake(question: str, **_: Any) -> Report:
        return Report(intent="scout_report", question=question, headline="Salah")

    monkeypatch.setattr(graph, "answer", fake)
    r = client.post(
        "/ask", json={"question": "Scout report for Salah"}, headers={"X-Request-ID": "abc"}
    )
    assert r.status_code == 200
    assert r.json()["headline"] == "Salah"
    assert r.headers["x-request-id"] == "abc"


def test_provider_failure_is_503(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    def fail(question: str, **_: Any) -> Report:
        raise ProviderError("quota")

    monkeypatch.setattr(graph, "answer", fail)
    r = client.post("/ask", json={"question": "Haaland vs Mbappe"})
    assert r.status_code == 503
    assert "unavailable" in r.json()["detail"]
    assert r.headers["x-request-id"]


def test_question_is_validated(client: TestClient) -> None:
    assert client.post("/ask", json={"question": ""}).status_code == 422
    assert client.post("/ask", json={"question": "x" * 501}).status_code == 422


def test_examples(client: TestClient) -> None:
    assert len(client.get("/examples").json()) >= 5


def test_report_with_numpy_values_serializes() -> None:
    import json

    import numpy as np

    from tactiq.pipeline.schemas import Fact

    rep = Report(
        intent="screen",
        question="q",
        table=[{"age": np.int64(21), "npg_p90": np.float64(0.5), "name": "A"}],
        facts=[Fact(id="r1.age", label="Age", value=np.int64(21), unit="years")],
    )
    data = json.loads(rep.model_dump_json())
    assert data["table"][0]["age"] == 21 and data["facts"][0]["value"] == 21
