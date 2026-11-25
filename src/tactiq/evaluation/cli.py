"""`tactiq-eval` command line."""

import typer

from tactiq.core.logging import configure_logging

app = typer.Typer(help="Evaluate TactIQ on the labelled question set.", no_args_is_help=True)


@app.callback()
def _main(log_level: str = typer.Option("INFO", help="Logging level.")) -> None:
    configure_logging(log_level)


@app.command()
def run(
    ids: str = typer.Option("", help="Comma-separated question ids, e.g. s01,c02 (default all)."),
    no_judge: bool = typer.Option(False, "--no-judge", help="Skip the faithfulness judge."),
    judge_model: str = typer.Option("", help="Pin one Gemini judge model for the whole run."),
) -> None:
    """Answer every question, score it, and write eval/results/<run>.json and .md."""
    from tactiq.evaluation import run as runner

    out = runner.run(
        [i for i in ids.split(",") if i] or None,
        use_judge=not no_judge,
        judge_model=judge_model or None,
    )
    typer.echo(f"\nResults: {out} and {out.with_suffix('.md')} (also eval/results/latest.md)")


@app.command()
def retrieval() -> None:
    """Evaluate retrieval alone (no LLM): BM25, dense, hybrid and rerank on labelled players."""
    from tactiq.evaluation import retrieval as r

    out = r.run()
    typer.echo(f"\nResults: {out.with_suffix('.md')} (also eval/results/retrieval-latest.md)")
