"""Typed errors. Each maps to a clear user-facing message (architecture §12)."""


class TactIQError(Exception):
    """Base class for all TactIQ errors."""


class ConfigError(TactIQError):
    """A config file is missing or invalid."""


class SourceError(TactIQError):
    """A data source could not be fetched or parsed."""


class QualityGateError(TactIQError):
    """Ingested data failed a quality gate, so the build stops."""


class EntityNotFound(TactIQError):
    """A player or team in the question could not be resolved."""


class SeasonUnavailable(TactIQError):
    """The requested season is outside the data snapshot."""


class ProviderError(TactIQError):
    """An LLM provider failed after retries and fallback."""
