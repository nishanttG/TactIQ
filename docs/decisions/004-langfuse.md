# 004 — Langfuse for tracing and evaluation; the judge is independent of the system

**Status:** Accepted · 2026-10-15 · **Revised:** 2026-11-03 (evaluation independence)

**Context.** The original evaluation had three problems. It never stored the retrieved contexts.
Its keyword-based "faithfulness" had a 0.65 floor. And it reported adjusted scores. We need
traces to debug individual answers and a way to compare runs.

The first draft of this decision used MiniCheck both at runtime (to drop unsupported sentences)
and in the eval (to score faithfulness). That is circular: the runtime removes exactly what
MiniCheck flags, so MiniCheck would then score the output close to 100% whatever its real
quality.

**Decision.**

- Langfuse (Cloud free tier first; self-hosting is possible later) for traces, the eval dataset,
  experiment runs and scores, integrated through the LangChain/LangGraph callback handler.
- Our own metrics are computed in Python and pushed as scores:
  - number accuracy (exact)
  - entity/season hit rate, intent accuracy, correct refusals (exact, against labels)
  - faithfulness from an **independent LLM judge** of a different model family than the writer
  - latency and tokens
- 30 answers are labelled by hand. The judge's agreement with these labels is reported next to
  its score, so readers know how much to trust it.
- MiniCheck stays at runtime as a filter only. Its scores may be logged for debugging but are
  never reported as faithfulness.
- RAGAS is optional: a one-time cross-check on about 20 answers.
- Scores are reported raw, with sample sizes. Targets are fixed before the first run.

**Why not LangSmith.** LangSmith is closed source and self-hosting is enterprise-only. Langfuse
is open source, needs one callback line, and keeps working if the pipeline later moves off
LangGraph.

**Why not RAGAS as the main evaluation.** Most answers are computed numbers, which an exact check
verifies better. RAGAS needs an LLM judge, which is slow on free limits and varies from run to run.
