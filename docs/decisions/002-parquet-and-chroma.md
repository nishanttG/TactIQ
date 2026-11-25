# 002 — Parquet for structured data, Chroma for blogs only

**Status:** Accepted · 2026-10-15

**Context.** The original build embedded about 70,000 "stat module" documents per player-season
in Chroma. The numbers lived only in metadata. Stat lookups went through semantic search, and
the LLM copied numbers out of the context, which produced errors such as a Wirtz report quoting
Salah's goals and assists.

**Decision.**

- Structured data (stats, values, ratings, match logs) is stored as parquet files and queried
  with pandas.
- Only blog chunks are embedded, in the Chroma collection `tactical_chunks`.
- `chunk_entities.parquet` links chunks to `player_id` and `team_id`.

**Why.**

- Embeddings cannot do exact matches or arithmetic.
- About 17k player-seasons (six seasons) fit comfortably in memory, so no database server is needed.
- Numbers are computed in code and can be checked, which the verify step and the eval rely on.

**Rejected.**

- A relational database (Postgres): unnecessary for static data of this size.
- DuckDB + dbt: splits the logic between SQL and Python while the analytics stay Python.
