# 009 — The writer references facts; code renders the numbers

**Status:** Accepted · 2026-11-03

**Context.** Success criterion S1 says every number in an answer matches the data. If the LLM
writes numbers into free text, checking them is fuzzy: "0.45 per 90", "45%", "top 10%" and
"nearly half a goal a game" can all describe the same fact. The original project had numbers
copied from the wrong player's context.

**Decision.**

- For each request, the intent handler builds a `FactSet`: a dict of fact IDs to typed values,
  for example `xg_p90 → Fact(value=0.45, unit="per90", season="2024-25", pool_size=212, source="understat")`.
- The writer LLM receives the fact IDs with their values and writes narrative using references
  such as `{f:xg_p90}` or `{f:xg_p90_pct}`. It is told never to write a number itself.
- `render.py` replaces each reference with the formatted value (units, rounding, percentile
  wording) in one place.
- `verify.py` rejects a draft if:
  - it contains a digit outside a fact reference (except allowed tokens such as season labels,
    formations like 4-3-3, and shirt numbers in quotes), or
  - it references a fact ID that is not in the `FactSet`.
- Tables and stat blocks in the report are built directly from the `FactSet`, not by the LLM.

**Why.**

- Number accuracy becomes a lookup, so S1 holds by construction and the eval can verify it
  exactly.
- Formatting is consistent across intents.
- A wrong-player number is impossible: the `FactSet` only holds facts for resolved IDs.

**Trade-offs.**

- The prose can read slightly stiffer. Prompt examples show natural phrasing around references.
- Small models sometimes write raw numbers anyway. The verify step catches this and triggers the
  single rewrite.

**Rejected.** Letting the LLM write numbers and checking them afterwards with fuzzy matching:
more failure modes and an unclear definition of "matches".
