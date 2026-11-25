# 006 — LangGraph for the query pipeline

**Status:** Accepted · 2026-10-15

**Context.** The query pipeline has conditional routing (refuse vs continue, blog retrieval vs web
fallback) and a bounded loop (verify → rewrite once). The original LangGraph code had two
problems. It set state keys that were never declared in the state schema, so LangGraph likely
dropped them. And it kept everything in one 2,200-line class.

**Decision.**

- Keep LangGraph with a fully declared, typed state.
- One small node per file.
- Routing functions are pure and unit-tested.
- The CRAG "is the context good enough" decision is a reranker score threshold, not an LLM grade.
- REFRAG decomposition and the LLM self-check agent are removed. The router's QueryPlan and the
  verify step (ADR 009) replace them.
- The verify → rewrite loop is bounded to one retry. After that, unsupported sentences are
  dropped and the report says so.
- The graph is compiled once at startup and reused by the CLI, API and eval runner.

**Why.**

- Explicit state and edges make the branches and retries readable and testable.
- Langfuse traces each node separately.
