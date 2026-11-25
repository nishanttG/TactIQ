"""Canonical season labels ("2020-21") and conversions."""

import re

from tactiq.core.errors import ConfigError

_SEASON = re.compile(r"^(\d{4})-(\d{2})$")


def parse_season(label: str) -> int:
    """Return the start year of a canonical season label, e.g. "2020-21" -> 2020."""
    match = _SEASON.match(label)
    if match is None:
        raise ConfigError(f"Season {label!r} is not in 'YYYY-YY' form, e.g. '2020-21'.")
    start, end = int(match.group(1)), int(match.group(2))
    if (start + 1) % 100 != end:
        raise ConfigError(f"Season {label!r} does not span consecutive years.")
    return start


def season_label(start_year: int) -> str:
    """Return the canonical label for a season starting in `start_year`, e.g. 2020 -> "2020-21"."""
    return f"{start_year}-{(start_year + 1) % 100:02d}"
