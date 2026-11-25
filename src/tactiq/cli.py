"""`tactiq` command line: ask questions."""

import typer
from tabulate import tabulate

from tactiq.core.errors import TactIQError
from tactiq.core.logging import configure_logging
from tactiq.pipeline.schemas import Report

app = typer.Typer(help="TactIQ football scouting assistant.", no_args_is_help=True)


@app.callback()
def _main(log_level: str = typer.Option("WARNING", help="Logging level.")) -> None:
    configure_logging(log_level)


def print_report(report: Report) -> None:
    if report.refusal:
        typer.echo(f"\n{report.refusal}\n")
        return
    typer.echo(f"\n{report.headline}\n")
    typer.echo(report.summary)
    if report.strengths:
        typer.echo("\nStrengths:")
        for s in report.strengths:
            typer.echo(f"  + {s}")
    if report.concerns:
        typer.echo("\nConcerns:")
        for c in report.concerns:
            typer.echo(f"  - {c}")
    if report.playing_style:
        typer.echo(f"\nPlaying style: {report.playing_style}")
        for e in report.evidence:
            dated = f" ({e.date})" if e.date else ""
            typer.echo(f"  [{e.id}] {e.title}{dated} {e.url}")
    if report.table:
        typer.echo("\n" + tabulate(report.table, headers="keys", tablefmt="simple"))
    if report.coverage_note:
        typer.echo(f"\nNot covered: {report.coverage_note}")
    if report.method_note:
        typer.echo(f"Method: {report.method_note}")
    for w in report.warnings:
        typer.echo(f"Note: {w}")
    typer.echo(f"\nSources: {'; '.join(report.sources)}. Data as of {report.data_as_of}.\n")


@app.command()
def ask(
    question: str = typer.Argument(..., help="Your question, in quotes."),
    json_out: bool = typer.Option(False, "--json", help="Print the full report as JSON."),
) -> None:
    """Answer a scouting question from the data."""
    from tactiq import observability
    from tactiq.pipeline.graph import answer

    try:
        report = answer(question, tags=["cli"])
    except TactIQError as exc:
        typer.echo(f"ERROR: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    finally:
        observability.flush()
    if json_out:
        typer.echo(report.model_dump_json(indent=2))
    else:
        print_report(report)
