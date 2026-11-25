"""`tactiq-features` command line."""

import typer

from tactiq.core.config import load_app_config, load_ingest_config
from tactiq.core.errors import TactIQError
from tactiq.core.logging import configure_logging

app = typer.Typer(help="Build TactIQ's comparable features.", no_args_is_help=True)


@app.callback()
def _main(log_level: str = typer.Option("INFO", help="Logging level.")) -> None:
    configure_logging(log_level)


@app.command()
def build() -> None:
    """Compute per-90s, percentiles and similar players from data/processed."""
    from tactiq.analytics import build as builder

    try:
        counts = builder.run(load_ingest_config(), load_app_config())
    except TactIQError as exc:
        typer.echo(f"\nERROR: {exc}", err=True)
        raise typer.Exit(code=1) from exc
    for name, rows in counts.items():
        typer.echo(f"{name}: {rows} rows")
