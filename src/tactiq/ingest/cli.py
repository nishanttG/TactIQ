"""`tactiq-ingest` command line (ADR 007)."""

import typer

from tactiq.core.config import load_ingest_config
from tactiq.core.errors import TactIQError
from tactiq.core.logging import configure_logging

app = typer.Typer(help="Build TactIQ's data from the configured sources.", no_args_is_help=True)


@app.callback()
def _main(log_level: str = typer.Option("INFO", help="Logging level.")) -> None:
    configure_logging(log_level)


def _fail(exc: TactIQError) -> None:
    typer.echo(f"\nERROR: {exc}", err=True)
    raise typer.Exit(code=1) from exc


@app.command()
def status() -> None:
    """Show the configured leagues, seasons and sources."""
    try:
        cfg = load_ingest_config()
    except TactIQError as exc:
        _fail(exc)
        return
    typer.echo(f"Seasons: {', '.join(cfg.seasons)} ({len(cfg.seasons)})")
    typer.echo(f"Leagues: {', '.join(league.name for league in cfg.leagues)}")
    for name, source in cfg.sources.items():
        state = "enabled" if source.enabled else "disabled"
        tables = f" tables={','.join(source.tables)}" if source.tables else ""
        typer.echo(f"Source {name}: {state}{tables}")


@app.command()
def run() -> None:
    """Fetch sources, build the processed tables, check quality, write the manifest."""
    from tactiq.ingest import pipeline  # heavy imports only when building

    try:
        ctx = pipeline.run(load_ingest_config())
    except TactIQError as exc:
        _fail(exc)
        return
    typer.echo(f"\nDone. Tables in {ctx.paths.processed}; report in {ctx.paths.reports}/quality.md")


@app.command()
def report() -> None:
    """Print the latest quality report."""
    cfg = load_ingest_config()
    path = cfg.paths.resolved().reports / "quality.md"
    if not path.exists():
        typer.echo("No report yet. Run `tactiq-ingest run` first.", err=True)
        raise typer.Exit(code=1)
    typer.echo(path.read_text())


@app.command()
def text(
    site: str = typer.Option("tfa", help="Site key (see tactiq.ingest.sources.articles.SITES)."),
    since: str = typer.Option("2020-08-01", help="Earliest sitemap date to fetch."),
    until: str = typer.Option("2026-06-30", help="Latest sitemap date to fetch."),
    types: str = typer.Option("", help="Comma-separated URL types, e.g. player-analysis."),
    limit: int = typer.Option(0, help="Stop after this many URLs (0 = all)."),
    urls_file: str = typer.Option("", help="Fetch exactly these URLs (one per line) instead."),
) -> None:
    """Fetch public articles for the text lane. Resumable: saved articles are skipped."""
    from tactiq.ingest.sources import articles

    cfg = load_ingest_config()
    raw = cfg.paths.resolved().raw
    chosen = articles.SITES[site]
    try:
        index = articles.discover(raw, chosen)
    except TactIQError as exc:
        _fail(exc)
        return
    window = index[(index["lastmod"] >= since) & (index["lastmod"] <= until)]
    if types:
        window = window[window["type"].isin(types.split(","))]
    urls = window.sort_values("lastmod", ascending=False)["url"].tolist()
    if urls_file:
        from pathlib import Path

        urls = [u.strip() for u in Path(urls_file).read_text().splitlines() if u.strip()]
    if limit:
        urls = urls[:limit]
    typer.echo(f"{chosen.name}: {len(index)} articles listed, {len(urls)} selected")
    counts = articles.fetch(raw, chosen, urls)
    typer.echo(f"Done: {counts}")


@app.command()
def index() -> None:
    """Chunk, tag and embed fetched articles into the search index (Chroma + parquet)."""
    from tactiq.core.config import load_app_config
    from tactiq.retrieval import build

    counts = build.run(load_ingest_config(), load_app_config())
    for name, n in counts.items():
        typer.echo(f"{name}: {n}")


@app.command()
def wiki(
    min_minutes: int = typer.Option(
        900, help="Players with at least this many minutes in a season."
    ),
    limit: int = typer.Option(0, help="Stop after this many players (0 = all)."),
) -> None:
    """Fetch Wikipedia 'Style of play' sections for in-scope players. Resumable."""
    import pandas as pd

    from tactiq.ingest.sources import wikipedia

    paths = load_ingest_config().paths.resolved()
    seasons = pd.read_parquet(paths.processed / "player_seasons.parquet")
    regulars = seasons[seasons["minutes"] >= min_minutes]
    ids = regulars.sort_values("minutes", ascending=False)["player_id"].drop_duplicates().tolist()
    if limit:
        ids = ids[:limit]
    typer.echo(f"wikipedia: {len(ids)} players with {min_minutes}+ minutes in a season")
    typer.echo(f"Done: {wikipedia.fetch(paths.raw, [int(i) for i in ids])}")
