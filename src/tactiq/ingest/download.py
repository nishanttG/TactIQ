"""Download a URL to a file safely: complete files only, clear errors."""

import logging
import urllib.error
import urllib.request
from pathlib import Path

from tactiq.core.errors import SourceError

log = logging.getLogger(__name__)

# Some hosts reject Python's default User-Agent ("Python-urllib/x.y") with 403.
USER_AGENT = "Mozilla/5.0 (compatible; TactIQ/0.1; personal research project)"


def download(url: str, dest: Path, *, timeout_s: float = 120, accept: str | None = None) -> Path:
    """Fetch `url` into `dest` unless it already exists. Returns `dest`."""
    if dest.exists():
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    tmp = dest.with_name(dest.name + ".part")
    headers = {"User-Agent": USER_AGENT}
    if accept:
        headers["Accept"] = accept
    log.info("downloading %s", url)
    try:
        with urllib.request.urlopen(
            urllib.request.Request(url, headers=headers), timeout=timeout_s
        ) as resp:
            tmp.write_bytes(resp.read())
    except urllib.error.HTTPError as exc:
        tmp.unlink(missing_ok=True)
        raise SourceError(f"Download failed with HTTP {exc.code}: {url}") from exc
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        tmp.unlink(missing_ok=True)
        raise SourceError(f"Download failed ({exc}): {url}") from exc
    tmp.rename(dest)
    return dest
