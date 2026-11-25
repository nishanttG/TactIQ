"""Runs the ingestion steps in order (docs/design/01-ingestion.md §3)."""

import logging
import time
from collections.abc import Callable

from tactiq.core.config import IngestConfig
from tactiq.core.errors import SourceError
from tactiq.ingest import manifest, quality
from tactiq.ingest.context import Context
from tactiq.ingest.sources import fbref, transfermarkt
from tactiq.ingest.steps import fb_tables, identity_step, merge, tm_tables

log = logging.getLogger(__name__)


def _fetch(ctx: Context) -> None:
    if not ctx.source_enabled("transfermarkt") or not ctx.source_enabled("fbref"):
        raise SourceError("v1 ingestion needs both 'transfermarkt' and 'fbref' enabled")
    transfermarkt.fetch(ctx.paths.raw)
    fbref.find_pages(ctx.paths.raw, ctx.cfg.seasons, ctx.cfg.sources["fbref"].tables)


STEPS: list[tuple[str, Callable[[Context], None]]] = [
    ("fetch", _fetch),
    ("transfermarkt tables", tm_tables.run),
    ("fbref tables", fb_tables.run),
    ("identity", identity_step.run),
    ("merge", merge.run),
    ("quality", quality.run),
]


def run(cfg: IngestConfig) -> Context:
    ctx = Context(cfg=cfg, paths=cfg.paths.resolved())
    for name, step in STEPS:
        t0 = time.monotonic()
        log.info("step %s ...", name)
        step(ctx)
        log.info("step %s done in %.1fs", name, time.monotonic() - t0)
    path = manifest.write(ctx)
    log.info("wrote %s", path)
    return ctx
