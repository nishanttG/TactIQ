"""Deterministic reading of the question before the router LLM (architecture §9).

Seasons, roles and "replacement" wording are found with patterns, because they are easy to get
right in code and costly when the LLM gets them wrong.
"""

import re

from tactiq.core.errors import SeasonUnavailable
from tactiq.pipeline.data import store
from tactiq.pipeline.resolve import seasons_in
from tactiq.pipeline.state import State

ROLE_PATTERNS = {
    "GK": r"goal ?keepers?|keepers?|goalies?",
    "CB": r"cent(re|er)[- ]?backs?|cbs?\b|central defenders?",
    "FB": r"full[- ]?backs?|wing[- ]?backs?|(right|left)[- ]?backs?",
    "DM": r"defensive midfielders?|holding midfielders?|number 6|\bdms?\b",
    "CM": r"central midfielders?|box[- ]to[- ]box|\bcms?\b",
    "AM": r"attacking midfielders?|number 10|playmakers?|\bams?\b",
    "W": r"wingers?|wide forwards?",
    "ST": r"strikers?|cent(re|er)[- ]forwards?|number 9|\bst\b",
}
SIMILAR = re.compile(r"\b(replace|replacement|similar|alternative|successor|like)\b", re.I)
# The player after "replacement for", "similar to", "like", ... (capitalised words).
SIMILAR_NAME = re.compile(
    r"(?:replace(?:ment)?(?: for)?|similar to|alternative to|successor (?:to|for)|like)\s+"
    r"((?:[A-ZÀ-Þ][\w'’.\-]*)(?:\s+(?:de |van |da |di |dos |del )?[A-ZÀ-Þ][\w'’.\-]*){0,3})"  # noqa: RUF001 - curly apostrophes in names
)


def roles_in(question: str) -> list[str]:
    return [role for role, pat in ROLE_PATTERNS.items() if re.search(pat, question, re.I)]


def run(state: State) -> State:
    try:
        seasons = seasons_in(state["question"], store().seasons[-1])
    except SeasonUnavailable as exc:
        return {"refusal": str(exc)}
    return {
        "seasons": seasons,
        "hint_roles": roles_in(state["question"]),
        "hint_similar": bool(SIMILAR.search(state["question"])),
        "hint_similar_name": similar_name(state["question"]),
    }


def similar_name(question: str) -> str | None:
    match = SIMILAR_NAME.search(question)
    return match.group(1).strip() if match else None
