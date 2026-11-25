"""HTTP API over `answer()` (docs/design/05-api-ui.md).

Run with `make api` (uvicorn, port 8000). The pipeline is synchronous, so `/ask` is a plain
`def` endpoint and FastAPI runs it in its worker thread pool.
"""

import logging
import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request, Response

from tactiq import observability
from tactiq.api.schemas import EXAMPLES, AskRequest, Health
from tactiq.core.errors import ProviderError, TactIQError
from tactiq.core.logging import configure_logging
from tactiq.pipeline.schemas import Report

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Load the feature tables once at startup so the first question is not slow."""
    configure_logging("INFO")
    from tactiq.pipeline.data import store

    try:
        store()
    except TactIQError as exc:  # serve anyway; /health reports it
        log.error("data not loaded: %s", exc)
    yield
    observability.flush()


app = FastAPI(
    title="TactIQ",
    version="0.1.0",
    summary="Football scouting answers with code-computed numbers and cited sources.",
    lifespan=lifespan,
)


@app.middleware("http")
async def request_id(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Every response carries X-Request-ID (taken from the request if given) and is logged."""
    rid = request.headers.get("x-request-id") or uuid.uuid4().hex[:12]
    request.state.request_id = rid
    t0 = time.monotonic()
    response = await call_next(request)
    response.headers["X-Request-ID"] = rid
    log.info(
        "%s %s %d %.2fs rid=%s",
        request.method,
        request.url.path,
        response.status_code,
        time.monotonic() - t0,
        rid,
    )
    return response


@app.get("/health")
def health() -> Health:
    """Liveness plus whether the data snapshot is loaded."""
    from tactiq.pipeline.data import store

    try:
        s = store()
    except TactIQError as exc:
        return Health(status="degraded", detail=str(exc))
    return Health(status="ok", player_seasons=len(s.features))


@app.get("/examples")
def examples() -> list[str]:
    """Questions that show each kind of answer."""
    return EXAMPLES


@app.post("/ask")
def ask(body: AskRequest, request: Request) -> Report:
    """Answer one question. Bad or unsupported questions come back as a Report with `refusal`."""
    from tactiq.pipeline.graph import answer

    try:
        return answer(body.question, tags=["api"], session_id=body.session_id)
    except ProviderError as exc:
        log.warning("provider failure rid=%s: %s", request.state.request_id, exc)
        raise HTTPException(
            status_code=503,
            detail="The language model is unavailable right now (free-tier limit or outage). "
            "Try again in a few minutes.",
        ) from exc
    except TactIQError as exc:
        log.exception("pipeline error rid=%s", request.state.request_id)
        raise HTTPException(status_code=500, detail=f"Could not answer: {exc}") from exc
    finally:
        observability.flush()
