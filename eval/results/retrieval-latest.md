# Retrieval evaluation 20261117-054220

42 players with a dedicated TFA scouting report and at least 3 other chunks mentioning them. Relevant = chunks of their own report. Query = the pipeline's playing-style query. No LLM involved.

| System | hit@5 | precision@5 | MRR@10 |
|---|---|---|---|
| random order (baseline) | 1.000 | 0.671 | 0.893 |
| bm25 | 1.000 | 0.705 | 0.850 |
| dense | 1.000 | 0.952 | 0.964 |
| dense, wider fetch (4x) | 1.000 | 0.952 | 0.964 |
| hybrid (rrf) | 1.000 | 0.905 | 0.960 |
| hybrid + rerank (used) | 1.000 | 0.833 | 0.944 |
| dense, no player filter | 0.976 | 0.886 | 0.929 |
