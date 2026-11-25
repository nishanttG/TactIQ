# 010 — Deliver a thin end-to-end slice first

**Status:** Accepted · 2026-11-03

**Context.** The first draft built all four structured sources, blogs, the full analytics layer
and nine intents before anything ran end to end. The original project grew wide before it worked,
and most of its problems were found late. This is a portfolio project: a small system that is
correct, tested and honestly measured is worth more than a large unfinished one.

**Decision.**

- **v1** covers one stats source plus the Transfermarkt dataset, three blog sources, three intents
  (`scout_report`, `comparison`, `screen`), the number and claim checks, a ~40-question eval,
  FastAPI, Streamlit and Docker.
- **v2** adds Understat, ClubElo, more blogs, the other six intents, role clustering, context
  adjustments and the Tavily fallback, each measured as an eval run.
- The architecture, data model and layout are designed for the full scope from the start, so v2
  adds modules instead of changing structure.
- A data spike (M0) comes before any other work, because every later step depends on which
  columns the sources actually provide.

**Why.**

- Integration problems (identity, rate limits, prompt behaviour) show up in the first weeks.
- The eval exists early, so every v2 addition is measured against a baseline.
- There is always a working, demonstrable version.
