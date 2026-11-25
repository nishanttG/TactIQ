"""Run the evaluation set and write results (docs/design/04-evaluation.md).

Each question is answered through the same `answer()` users get. Results go to
eval/results/<run_id>.json and .md (committed, so the README can cite them) and, when Langfuse is
configured, each question's trace gets the scores and the run is one Langfuse session.
"""

import json
import logging
import statistics
import time
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd
import yaml

from tactiq import observability
from tactiq.core.config import PROJECT_ROOT, ModelSpec, load_app_config, load_ingest_config
from tactiq.core.errors import TactIQError
from tactiq.evaluation import checks
from tactiq.evaluation.judge import judge
from tactiq.llm.providers import override_models, usage_scope
from tactiq.pipeline.graph import answer

log = logging.getLogger(__name__)
DATASET = PROJECT_ROOT / "eval" / "dataset" / "questions.yaml"
RESULTS = PROJECT_ROOT / "eval" / "results"


def load_questions(ids: list[str] | None = None) -> list[dict[str, Any]]:
    qs = list(yaml.safe_load(DATASET.read_text())["questions"])
    return [q for q in qs if not ids or q["id"] in ids]


def _tables() -> checks.Tables:
    feats = load_ingest_config().paths.resolved().features
    return checks.Tables(
        pd.read_parquet(feats / "player_season_features.parquet"),
        pd.read_parquet(feats / "percentiles.parquet"),
    )


def run_one(q: dict[str, Any], t: checks.Tables, run_id: str, use_judge: bool) -> dict[str, Any]:
    t0 = time.monotonic()
    with usage_scope() as calls:
        try:
            report = answer(q["question"], tags=["eval", run_id], session_id=run_id)
            error = None
        except TactIQError as exc:
            report, error = None, f"{type(exc).__name__}: {exc}"
    seconds = time.monotonic() - t0
    record: dict[str, Any] = {
        "id": q["id"],
        "question": q["question"],
        "expected_intent": q["expect"]["intent"],
        "seconds": round(seconds, 2),
        "error": error,
        "llm_calls": [asdict(c) for c in calls],
        "input_tokens": sum(c.input_tokens for c in calls),
        "output_tokens": sum(c.output_tokens for c in calls),
        "all_cached": bool(calls) and all(c.cached for c in calls),
        "writer_calls": sum(c.role == "writer" for c in calls),
        "fallback_used": any(c.provider != "groq" for c in calls if c.role in ("router", "writer")),
    }
    if report is None:
        # A crash or provider/quota failure is not a wrong answer: no checks are recorded, the
        # question is reported under "errors" and left out of every quality mean.
        record["checks"] = {}
        return record
    result = checks.check(report, q["expect"], t)
    record.update(
        intent=report.intent,
        refusal=report.refusal,
        headline=report.headline,
        players=[(p.name, p.season) for p in report.players],
        warnings=report.warnings,
        notes=result.notes,
        trace_id=report.trace_id,
    )
    if use_judge and report.refusal is None:
        try:
            with usage_scope() as judge_calls:
                scores = judge(report)
            record["judge_model"] = next((c.model for c in judge_calls if c.role == "judge"), None)
            result.checks["faithfulness"] = scores.faithfulness
            result.checks["answer_relevance"] = scores.answer_relevance
            result.checks["context_precision"] = scores.context_precision
            record["judge_flags"] = scores.flags
        except TactIQError as exc:
            record["judge_error"] = str(exc)
    record["checks"] = result.checks
    for name, value in result.checks.items():
        if value is not None:
            observability.score(report.trace_id, name, value)
    return record


def summarise(records: list[dict[str, Any]]) -> dict[str, Any]:
    metrics = sorted({k for r in records for k in r.get("checks", {})})

    def mean_of(rows: list[dict[str, Any]], metric: str) -> tuple[float | None, int]:
        vals = [r["checks"][metric] for r in rows if r.get("checks", {}).get(metric) is not None]
        return (round(statistics.fmean(vals), 3) if vals else None), len(vals)

    answered = [r for r in records if r["error"] is None]
    groups = {"all": answered} | {
        g: [r for r in answered if r["expected_intent"] == g]
        for g in ("scout_report", "comparison", "screen", "refusal")
    }
    table = {g: {m: mean_of(rows, m) for m in metrics} for g, rows in groups.items()}
    live = [r for r in records if not r["all_cached"] and r["error"] is None]
    secs = sorted(r["seconds"] for r in live)
    return {
        "questions": len(records),
        "answered": len(answered),
        "errors": len(records) - len(answered),
        "error_ids": [r["id"] for r in records if r["error"] is not None],
        "judge_errors": sum("judge_error" in r for r in records),
        "metrics": table,
        "latency_p50_s": round(statistics.median(secs), 1) if secs else None,
        "latency_p95_s": round(secs[int(0.95 * (len(secs) - 1))], 1) if secs else None,
        "latency_sample": len(secs),
        "mean_input_tokens": round(statistics.fmean(r["input_tokens"] for r in live))
        if live
        else None,
        "mean_output_tokens": round(statistics.fmean(r["output_tokens"] for r in live))
        if live
        else None,
        "rewrites": sum(max(r["writer_calls"] - 1, 0) for r in answered),
        "fallback_used": sum(r["fallback_used"] for r in answered),
    }


def to_markdown(run_id: str, summary: dict[str, Any], records: list[dict[str, Any]]) -> str:
    groups = list(summary["metrics"])
    metrics = list(summary["metrics"]["all"])
    lines = [f"# Evaluation run {run_id}", ""]
    if summary["errors"]:
        lines += [
            f"> **Incomplete run:** {summary['errors']} of {summary['questions']} questions "
            "failed (provider error or quota) and are excluded from every mean below. "
            "Do not compare this run with complete runs.",
            "",
        ]
    lines += [
        f"{summary['questions']} questions: {summary['answered']} answered, "
        f"{summary['errors']} errors, {summary['judge_errors']} judge errors. "
        "Each cell: mean (number of answered questions the metric applies to).",
        "",
        "| Metric | " + " | ".join(groups) + " |",
        "|---" * (len(groups) + 1) + "|",
    ]
    for m in metrics:
        cells = []
        for g in groups:
            value, n = summary["metrics"][g][m]
            cells.append("—" if value is None else f"{value:.3f} ({n})")
        lines.append(f"| {m} | " + " | ".join(cells) + " |")
    lines += [
        "",
        f"- Latency (uncached answers, n={summary['latency_sample']}): "
        f"p50 {summary['latency_p50_s']} s, p95 {summary['latency_p95_s']} s",
        f"- Mean tokens per uncached answer: {summary['mean_input_tokens']} in, "
        f"{summary['mean_output_tokens']} out",
        f"- Writer rewrites triggered by the verifier: {summary['rewrites']}",
        f"- Questions where the fallback provider was used: {summary['fallback_used']}",
        "",
        "## Failures and flags",
        "",
    ]
    for r in records:
        bad = {k: v for k, v in r.get("checks", {}).items() if v is not None and v < 1}
        flags = r.get("judge_flags", [])
        if bad or r["error"] or flags:
            lines.append(f"- **{r['id']}** {r['question']}")
            if r["error"]:
                lines.append(f"  - error: {r['error']}")
            for k, v in bad.items():
                lines.append(f"  - {k}: {v:.2f}")
            for note in r.get("notes", []):
                lines.append(f"  - {note}")
            for f in flags[:3]:
                lines.append(
                    f"  - judge ({f['verdict']}): {f['sentence'][:140]} — {f['reason'][:140]}"
                )
    return "\n".join(lines) + "\n"


def run(
    ids: list[str] | None = None, use_judge: bool = True, judge_model: str | None = None
) -> Path:
    """Run the set. `judge_model` pins one Gemini judge for the whole run (consistent scoring)."""
    if judge_model:
        spec = ModelSpec(provider="gemini", model=judge_model)
        with override_models("judge", [spec]):
            return _run(ids, use_judge, judge_model)
    return _run(ids, use_judge, None)


def _run(ids: list[str] | None, use_judge: bool, judge_model: str | None) -> Path:
    run_id = datetime.now(UTC).strftime("%Y%m%d-%H%M%S")
    questions = load_questions(ids)
    t = _tables()
    records = []
    for i, q in enumerate(questions, start=1):
        rec = run_one(q, t, run_id, use_judge)
        records.append(rec)
        log.info(
            "[%d/%d] %s %.1fs %s",
            i,
            len(questions),
            q["id"],
            rec["seconds"],
            {k: v for k, v in rec.get("checks", {}).items() if v is not None},
        )
    observability.flush()
    summary = summarise(records)
    RESULTS.mkdir(parents=True, exist_ok=True)
    meta = {
        "run_id": run_id,
        "models": load_app_config().llm.model_dump(mode="json"),
        "ids": ids,
        "judge_model_pinned": judge_model,
    }
    out = RESULTS / f"{run_id}.json"
    out.write_text(
        json.dumps(
            {"meta": meta, "summary": summary, "records": records},
            indent=2,
            default=str,
            ensure_ascii=False,
        )
    )
    md = to_markdown(run_id, summary, records)
    (RESULTS / f"{run_id}.md").write_text(md)
    if not summary["errors"]:
        (RESULTS / "latest.md").write_text(md)  # an incomplete run never replaces latest
    else:
        log.warning("incomplete run: %d errors (%s)", summary["errors"], summary["error_ids"])
    return out
