"""Langfuse tracing (ADR 004). Off unless the LANGFUSE_* keys are set in .env.

One trace per `answer()`: a top-level span with the question and report, and below it every
LangGraph node and LLM call (prompts, outputs, tokens, latency) via the LangChain callback.
"""

import logging
from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache
from typing import Any

from tactiq.core.config import get_secrets

log = logging.getLogger(__name__)


@cache
def client() -> Any | None:
    """The Langfuse client, or None when tracing is not configured."""
    s = get_secrets()
    if not (s.langfuse_public_key and s.langfuse_secret_key):
        return None
    from langfuse import Langfuse

    return Langfuse(
        public_key=s.langfuse_public_key,
        secret_key=s.langfuse_secret_key,
        host=s.langfuse_host or "https://cloud.langfuse.com",
    )


@contextmanager
def trace(
    name: str, question: str, tags: list[str] | None = None, session_id: str | None = None
) -> Iterator[dict[str, Any]]:
    """Wrap one request. Yields {"callbacks": [...], "span": span|None, "trace_id": str|None}."""
    lf = client()
    if lf is None:
        yield {"callbacks": [], "span": None, "trace_id": None}
        return
    from langfuse import propagate_attributes
    from langfuse.langchain import CallbackHandler

    with (
        lf.start_as_current_observation(name=name, as_type="chain", input=question) as span,
        propagate_attributes(trace_name=name, tags=tags or [], session_id=session_id),
    ):
        yield {
            "callbacks": [CallbackHandler()],
            "span": span,
            "trace_id": lf.get_current_trace_id(),
        }


def score(trace_id: str | None, name: str, value: float, comment: str | None = None) -> None:
    lf = client()
    if lf is None or trace_id is None:
        return
    lf.create_score(
        trace_id=trace_id, name=name, value=float(value), data_type="NUMERIC", comment=comment
    )


def flush() -> None:
    lf = client()
    if lf is not None:
        lf.flush()
