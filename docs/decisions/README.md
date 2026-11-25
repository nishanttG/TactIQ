# Decision records

Each decision is recorded in a short note: the context, what was decided, and why.
The overall design is in [../architecture.md](../architecture.md).

| # | Decision | Status |
|---|---|---|
| 001 | [uv for packaging](001-uv.md) | Accepted |
| 002 | [Parquet for structured data, Chroma for blogs only](002-parquet-and-chroma.md) | Accepted |
| 003 | [Groq and Gemini behind one provider layer, no local LLM](003-llm-models.md) | Accepted (revised 2026-11-03) |
| 004 | [Langfuse for tracing and evaluation; independent judge](004-langfuse.md) | Accepted (revised 2026-11-03) |
| 005 | [bge-small-en-v1.5 embeddings](005-embeddings.md) | Accepted |
| 006 | [LangGraph for the query pipeline](006-langgraph.md) | Accepted (revised 2026-11-03) |
| 007 | [Plain Python ingestion pipeline with a CLI](007-ingestion-framework.md) | Accepted |
| 008 | [Fixed intent handlers plus a `screen` intent instead of a tool-calling agent](008-intent-handlers.md) | Accepted |
| 009 | [The writer references facts; code renders the numbers](009-fact-references.md) | Accepted |
| 010 | [Deliver a thin end-to-end slice first](010-thin-slice-delivery.md) | Accepted |
| 011 | [Own player IDs with a source crosswalk](011-player-identity.md) | Accepted |
| 012 | [Data sources after FBref lost its Opta data](012-data-sources.md) | Accepted |
