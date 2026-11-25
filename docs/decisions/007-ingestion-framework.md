# 007 — Plain Python ingestion pipeline with a CLI

**Status:** Accepted · 2026-10-15

**Context.**

- The original data was built by running notebook cells by hand, partly out of order.
- The `day1`/`day2` scripts were broken stubs.
- The build was not reproducible, and it contained a merge bug.

**Decision.** A Python package `tactiq.ingest`:

- source modules that download into an append-only raw cache
- step functions that turn files into files
- skip-if-unchanged logic
- one CLI: `tactiq-ingest run|status|report`

**Alternatives considered.**

- **Dagster:** asset lineage UI, but heavy for a one-time static build. The step functions can
  be wrapped as Dagster assets later if wanted.
- **DuckDB + dbt:** good for SQL transforms, but the analytics (clustering, similarity) are
  Python, so this would split the logic across two languages.

**Why.** It is the simplest option that is reproducible, testable and readable.
