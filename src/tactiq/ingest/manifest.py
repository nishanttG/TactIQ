"""Build manifest: what went in and what came out of one ingestion run."""

import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

from tactiq import __version__
from tactiq.core.config import CONFIG_DIR, PROJECT_ROOT
from tactiq.ingest.context import Context


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _git_commit() -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=PROJECT_ROOT,
            capture_output=True,
            text=True,
            check=True,
            timeout=5,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return out.stdout.strip() or None


def write(ctx: Context) -> Path:
    raw_files = sorted(p for p in ctx.paths.raw.rglob("*") if p.is_file() and p.suffix != ".part")
    manifest = {
        "built_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "tactiq_version": __version__,
        "git_commit": _git_commit(),
        "config_sha256": _sha256(CONFIG_DIR / "ingest.yaml"),
        "seasons": ctx.cfg.seasons,
        "leagues": [lg.code for lg in ctx.cfg.leagues],
        "inputs": {str(p.relative_to(ctx.paths.raw)): _sha256(p) for p in raw_files},
        "outputs": {name: len(df) for name, df in sorted(ctx.tables.items())},
    }
    path = ctx.paths.raw.parent / "manifest.json"
    path.write_text(json.dumps(manifest, indent=2))
    return path
