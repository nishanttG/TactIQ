from tactiq.evaluation.run import summarise, to_markdown


def rec(qid: str, error: str | None = None, **checks: float) -> dict[str, object]:
    return {
        "id": qid,
        "question": "q",
        "expected_intent": "scout_report",
        "error": error,
        "checks": checks,
        "seconds": 10.0,
        "all_cached": False,
        "input_tokens": 100,
        "output_tokens": 10,
        "writer_calls": 1,
        "fallback_used": False,
    }


def test_errors_are_excluded_from_quality_means() -> None:
    records = [rec("s01", intent_correct=1.0), rec("s02", error="LLMUnavailable: quota")]
    summary = summarise(records)
    assert summary["errors"] == 1 and summary["answered"] == 1
    assert summary["error_ids"] == ["s02"]
    assert summary["metrics"]["all"]["intent_correct"] == (1.0, 1)
    assert "Incomplete run" in to_markdown("r", summary, records)


def test_complete_run_has_no_warning() -> None:
    records = [rec("s01", intent_correct=1.0)]
    assert "Incomplete run" not in to_markdown("r", summarise(records), records)
