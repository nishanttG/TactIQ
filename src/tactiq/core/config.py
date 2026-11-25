"""Config loading. YAML files in `config/` hold settings; secrets come from `.env` (P6)."""

from functools import cache
from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from tactiq.core.errors import ConfigError
from tactiq.core.seasons import parse_season

PROJECT_ROOT = Path(__file__).resolve().parents[3]
CONFIG_DIR = PROJECT_ROOT / "config"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class League(_Strict):
    code: str
    name: str
    transfermarkt: str
    fbref: int


class SourceConfig(_Strict):
    enabled: bool = True
    tables: list[str] = Field(default_factory=list)
    request_delay_s: float = 0.0


class Paths(_Strict):
    raw: Path
    processed: Path
    features: Path
    reports: Path
    chroma: Path

    def resolved(self, root: Path = PROJECT_ROOT) -> "Paths":
        """The same paths, made absolute against the project root."""
        return Paths(**{name: root / getattr(self, name) for name in type(self).model_fields})


class Quality(_Strict):
    min_minutes_for_gate: int
    min_match_rate: float = Field(ge=0, le=1)
    min_birth_year_agreement: float = Field(ge=0, le=1)


class IngestConfig(_Strict):
    seasons: list[str]
    leagues: list[League]
    sources: dict[str, SourceConfig]
    paths: Paths
    quality: Quality

    @field_validator("seasons")
    @classmethod
    def _seasons_valid_and_ordered(cls, seasons: list[str]) -> list[str]:
        starts = [parse_season(s) for s in seasons]
        if starts != sorted(set(starts)):
            raise ValueError("seasons must be unique and in ascending order")
        return seasons


class ModelSpec(_Strict):
    provider: str
    model: str
    reasoning_effort: str | None = None


class RoleSpec(_Strict):
    primary: ModelSpec
    fallback: ModelSpec | None = None
    # Tried after `fallback`, in order. Free tiers have small per-model daily quotas.
    more_fallbacks: list[ModelSpec] = Field(default_factory=list)

    def chain(self) -> list[ModelSpec]:
        return [s for s in (self.primary, self.fallback, *self.more_fallbacks) if s and s.model]


class LLMConfig(_Strict):
    roles: dict[str, RoleSpec]
    temperature: float
    timeout_s: float
    max_retries: int
    cache_dir: Path


class RetrievalConfig(_Strict):
    embedding_model: str
    reranker_model: str
    collection: str
    candidates: int
    top_k: int
    min_rerank_score: float
    web_fallback: bool = False
    web_max_results: int = 5
    web_exclude_domains: list[str] = Field(default_factory=list)


class AnalyticsConfig(_Strict):
    min_minutes_for_percentiles: int


class AppConfig(_Strict):
    llm: LLMConfig
    retrieval: RetrievalConfig
    analytics: AnalyticsConfig
    data_as_of: str


class Secrets(BaseSettings):
    """API keys from the environment or `.env`. All optional until a component needs one."""

    model_config = SettingsConfigDict(
        env_file=PROJECT_ROOT / ".env", env_file_encoding="utf-8", extra="ignore"
    )

    groq_api_key: str | None = None
    google_api_key: str | None = None
    langfuse_public_key: str | None = None
    langfuse_secret_key: str | None = None
    langfuse_host: str | None = None
    guardian_api_key: str | None = None
    tavily_api_key: str | None = None
    wikimedia_contact: str | None = None


def _read_yaml(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise ConfigError(f"Config file not found: {path}")
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict):
        raise ConfigError(f"Config file {path} must contain a mapping at the top level.")
    return data


def load_ingest_config(path: Path | None = None) -> IngestConfig:
    path = path or CONFIG_DIR / "ingest.yaml"
    try:
        return IngestConfig.model_validate(_read_yaml(path))
    except ValidationError as exc:
        raise ConfigError(f"Invalid {path.name}:\n{exc}") from exc


def load_app_config(path: Path | None = None) -> AppConfig:
    path = path or CONFIG_DIR / "app.yaml"
    try:
        return AppConfig.model_validate(_read_yaml(path))
    except ValidationError as exc:
        raise ConfigError(f"Invalid {path.name}:\n{exc}") from exc


@cache
def get_secrets() -> Secrets:
    return Secrets()
