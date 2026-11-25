# 008 — Fixed intent handlers plus a `screen` intent instead of a tool-calling agent

**Status:** Accepted · 2026-10-15

**Context.** Questions fall into report types: scout report, evaluation, comparison, trend, stat
query, tactical fit, transfer value and team analysis. Open-ended stat questions ("most
progressive carries among U21s in Serie A") and replacement searches don't fit any of these.

**Decision.**

- Each intent has a handler with three parts:
  - which data it needs
  - a Pydantic output schema
  - a prompt template (position-specific for scout reports)
- A `screen` intent covers open-ended questions. The router fills structured filters (league,
  position, age, minutes, value, contract, metric, sort, limit, or "similar to X"), and pandas
  executes them on the feature tables.
- A deterministic pre-parse (season regex, rapidfuzz names) runs before the router LLM.

**Alternatives considered.**

- A **tool-calling agent**, where the LLM picks tools itself. It is more flexible, but less
  predictable, uses more tokens, is harder to evaluate, and is unreliable with small free-plan
  models. It may be revisited as a fallback for questions no handler covers.
- **Text-to-SQL or text-to-pandas.** The model writes code, which is error-prone. Structured
  filters are safer.
