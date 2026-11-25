# Retrieval evaluation 20261117-050757

38 players with a dedicated TFA scouting report and at least 3 other chunks mentioning them. Relevant = chunks of their own report. Query = the pipeline's playing-style query. No LLM involved.

| System | hit@5 | precision@5 | MRR@10 |
|---|---|---|---|
| random order (baseline) | 1.000 | 0.500 | 0.718 |
| bm25 | 1.000 | 0.589 | 0.849 |
| dense | 0.947 | 0.668 | 0.904 |
| dense, wider fetch (4x) | 0.947 | 0.668 | 0.904 |
| hybrid (rrf) | 1.000 | 0.700 | 0.956 |
| hybrid + rerank (used) | 1.000 | 0.674 | 0.956 |
| dense, no player filter | 1.000 | 0.900 | 0.947 |
