"""Prune old weekly builds from data/drafts (runs are never touched).

Every build is regenerable from its run in about a minute, and they are ~50 MB a week, so the
app deletes weekly builds older than KEEP_BUILD_WEEKS (default 8) at startup. The newest few
weeks are always kept, and only `draft-YYYY-MM-DD.*` files are considered.
"""

from __future__ import annotations

import logging
import os
import re
from datetime import date, datetime, timedelta
from pathlib import Path

DRAFTS_DIR = Path("data/drafts")
DEFAULT_KEEP_WEEKS = 8
ALWAYS_KEEP_NEWEST = 4  # distinct service dates, regardless of age

_WEEKLY = re.compile(r"^draft-(\d{4}-\d{2}-\d{2})\.(?:key|pdf|probundle|fit\.json)$")
logger = logging.getLogger("worship_deck")


def keep_weeks() -> int:
    try:
        return max(1, int(os.environ.get("KEEP_BUILD_WEEKS", DEFAULT_KEEP_WEEKS)))
    except ValueError:
        return DEFAULT_KEEP_WEEKS


def _weekly_files(drafts: Path) -> list[tuple[date, Path]]:
    out = []
    if drafts.is_dir():
        for p in drafts.iterdir():
            m = _WEEKLY.match(p.name)
            if m and p.is_file():
                try:
                    out.append((date.fromisoformat(m.group(1)), p))
                except ValueError:
                    pass
    return out


def usage(drafts: Path | None = None) -> dict:
    files = _weekly_files(drafts or DRAFTS_DIR)
    return {"files": len(files), "bytes": sum(p.stat().st_size for _, p in files)}


def prune(weeks: int | None = None, today: date | None = None, drafts: Path | None = None) -> dict:
    """Delete weekly builds older than `weeks`, always keeping the newest few dates."""
    drafts = drafts or DRAFTS_DIR
    weeks = weeks or keep_weeks()
    today = today or datetime.now().astimezone().date()
    files = _weekly_files(drafts)
    protected = set(sorted({d for d, _ in files}, reverse=True)[:ALWAYS_KEEP_NEWEST])
    cutoff = today - timedelta(weeks=weeks)
    deleted, freed = [], 0
    for d, p in files:
        if d < cutoff and d not in protected:
            size = p.stat().st_size
            try:
                p.unlink()
            except OSError:
                continue
            deleted.append(p.name)
            freed += size
            logger.info("pruned old build %s (%.1f MB)", p.name, size / 1e6)
    return {"deleted": deleted, "bytes_freed": freed}
