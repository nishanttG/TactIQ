"""Turn facts into text, and fact references into rendered values (ADR 009)."""

import math
import re

from tactiq.pipeline.schemas import Fact

REF = re.compile(r"\{f:([a-z0-9_.]+)\}")


def ordinal(n: int) -> str:
    suffix = "th" if 10 <= n % 100 <= 20 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suffix}"


def euros(value: float) -> str:
    if value >= 1_000_000:
        millions = value / 1_000_000
        return (
            f"€{millions:.0f}M" if millions >= 10 or millions.is_integer() else f"€{millions:.1f}M"
        )
    return f"€{value / 1000:.0f}K"


def render_fact(fact: Fact) -> str:
    v = fact.value
    if v is None or (isinstance(v, float) and math.isnan(v)):
        return "n/a"
    match fact.unit:
        case "per90":
            return f"{v:.2f} per 90"
        case "pct":
            return f"{v:.1f}%"
        case "percentile":
            text = f"{ordinal(round(v))} percentile"
            if fact.pool:
                text += f" among {fact.pool}"
            return text
        case "eur":
            return euros(float(v))
        case "count" | "minutes":
            return f"{round(v):,}"
        case "years":
            return f"{math.floor(v)}"
        case "cm":
            return f"{round(v)} cm"
        case "similarity":
            return f"{v:.2f}"
        case _:
            return str(v)


_DOUBLED = re.compile(r"\b(per 90|percentile)( \1)+\b")
# The writer sometimes adds the unit after a reference that already renders it.
_UNIT_AFTER_REF = re.compile(
    r"(\{f:[a-z0-9_.]+\.pct\})\s+percentile\b|"
    r"(\{f:[a-z0-9_.]+_p90\})\s+per 90\b"
)


def render_text(text: str, facts: dict[str, Fact]) -> str:
    """Replace every {f:id} with its rendered value. Unknown IDs are left for verify to catch."""
    text = _UNIT_AFTER_REF.sub(lambda m: m.group(1) or m.group(2), text)
    out = REF.sub(
        lambda m: render_fact(facts[m.group(1)]) if m.group(1) in facts else m.group(0), text
    )
    return _DOUBLED.sub(r"\1", out)


def rating(fact: Fact) -> str | None:
    """Direction-aware reading of a percentile: 'strong', 'average' or 'weak'."""
    if fact.unit != "percentile" or fact.higher_is_better is None:
        return None
    score = fact.value if fact.higher_is_better else 100 - fact.value
    return "strong" if score >= 75 else "weak" if score <= 25 else "average"


def fact_list_for_prompt(facts: dict[str, Fact]) -> str:
    """One line per fact for the writer: id, label, rendered value, and how good it is."""
    lines = []
    for fact in facts.values():
        line = f"- {{f:{fact.id}}} = {fact.label}: {render_fact(fact)}"
        if fact.higher_is_better is False and fact.unit != "percentile":
            line += " (lower is better)"
        if (r := rating(fact)) is not None:
            line += f" -> rating: {r}"
        lines.append(line)
    return "\n".join(lines)
