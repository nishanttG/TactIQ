"""One way to call an LLM: structured output, fallback provider, disk cache (ADR 003)."""

import contextvars
import hashlib
import json
import logging
import time
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from functools import cache
from typing import Any, cast

import diskcache
from langchain_core.language_models import BaseChatModel
from pydantic import BaseModel, ValidationError

from tactiq.core.config import PROJECT_ROOT, AppConfig, ModelSpec, get_secrets, load_app_config
from tactiq.core.errors import ProviderError

log = logging.getLogger(__name__)
Messages = list[tuple[str, str]]


@dataclass(frozen=True)
class Usage:
    """One LLM call, for latency and token reporting (ADR 004)."""

    role: str
    provider: str
    model: str
    input_tokens: int
    output_tokens: int
    seconds: float
    cached: bool


_USAGE: contextvars.ContextVar[list[Usage] | None] = contextvars.ContextVar("usage", default=None)


@contextmanager
def usage_scope() -> Iterator[list[Usage]]:
    """Collect every LLM call made inside the block."""
    calls: list[Usage] = []
    token = _USAGE.set(calls)
    try:
        yield calls
    finally:
        _USAGE.reset(token)


def _record(usage: Usage) -> None:
    calls = _USAGE.get()
    if calls is not None:
        calls.append(usage)


@cache
def _config() -> AppConfig:
    return load_app_config()


@cache
def _cache() -> diskcache.Cache:
    return diskcache.Cache(str(PROJECT_ROOT / _config().llm.cache_dir))


def _chat_model(spec: ModelSpec) -> BaseChatModel:
    cfg = _config().llm
    secrets = get_secrets()
    if spec.provider == "groq":
        from langchain_groq import ChatGroq

        if not secrets.groq_api_key:
            raise ProviderError("GROQ_API_KEY is not set in .env")
        kwargs: dict[str, Any] = {}
        if spec.reasoning_effort:
            kwargs["reasoning_effort"] = spec.reasoning_effort
        return ChatGroq(
            model=spec.model,
            temperature=cfg.temperature,
            timeout=cfg.timeout_s,
            max_retries=cfg.max_retries,
            api_key=secrets.groq_api_key,
            **kwargs,
        )
    if spec.provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI

        if not secrets.google_api_key:
            raise ProviderError("GOOGLE_API_KEY is not set in .env")
        return ChatGoogleGenerativeAI(
            model=spec.model,
            timeout=cfg.timeout_s,
            max_retries=cfg.max_retries,
            google_api_key=secrets.google_api_key,
        )
    raise ProviderError(f"Unknown provider {spec.provider!r} in config/app.yaml")


def _key(spec: ModelSpec, schema: type[BaseModel], messages: Messages) -> str:
    payload = json.dumps(
        [spec.provider, spec.model, schema.__name__, schema.model_json_schema(), messages],
        sort_keys=True,
    )
    return hashlib.sha256(payload.encode()).hexdigest()


def _call[T: BaseModel](role: str, spec: ModelSpec, schema: type[T], messages: Messages) -> T:
    key = _key(spec, schema, messages)
    cached = _cache().get(key)
    if cached is not None:
        _record(Usage(role, spec.provider, spec.model, 0, 0, 0.0, cached=True))
        return schema.model_validate_json(cached)
    # Groq's tool-calling path sometimes invents a tool name; its JSON-schema mode is reliable.
    method = "json_schema" if spec.provider == "groq" else "function_calling"
    model = _chat_model(spec).with_structured_output(schema, method=method, include_raw=True)
    t0 = time.monotonic()
    out = cast(dict[str, Any], model.invoke(messages))  # include_raw=True returns a dict
    seconds = time.monotonic() - t0
    if out.get("parsing_error") or out.get("parsed") is None:
        raise ValueError(f"unparseable structured output: {out.get('parsing_error')}")
    result = out["parsed"]
    if not isinstance(result, schema):
        result = schema.model_validate(result)
    meta = getattr(out.get("raw"), "usage_metadata", None) or {}
    _record(
        Usage(
            role,
            spec.provider,
            spec.model,
            int(meta.get("input_tokens", 0)),
            int(meta.get("output_tokens", 0)),
            round(seconds, 2),
            cached=False,
        )
    )
    _cache().set(key, result.model_dump_json())
    return result


_OVERRIDES: contextvars.ContextVar[dict[str, list[ModelSpec]] | None] = contextvars.ContextVar(
    "overrides", default=None
)


@contextmanager
def override_models(role: str, specs: list[ModelSpec]) -> Iterator[None]:
    """Use exactly these models for a role inside the block (e.g. pin one eval judge)."""
    token = _OVERRIDES.set({**(_OVERRIDES.get() or {}), role: specs})
    try:
        yield
    finally:
        _OVERRIDES.reset(token)


def structured[T: BaseModel](role: str, schema: type[T], messages: Messages) -> T:
    """Call the role's models in order (primary, fallbacks). Raises ProviderError if all fail."""
    role_spec = _config().llm.roles.get(role)
    if role_spec is None:
        raise ProviderError(f"No LLM role {role!r} in config/app.yaml")
    errors = []
    for spec in (_OVERRIDES.get() or {}).get(role) or role_spec.chain():
        try:
            return _call(role, spec, schema, messages)
        except ProviderError:
            raise
        except (ValidationError, Exception) as exc:  # noqa: BLE001 - any provider failure falls back
            log.warning("%s/%s failed for %s: %s", spec.provider, spec.model, role, exc)
            errors.append(f"{spec.provider}/{spec.model}: {type(exc).__name__}: {exc}")
    raise ProviderError(f"All models failed for role {role!r}:\n  " + "\n  ".join(errors))
