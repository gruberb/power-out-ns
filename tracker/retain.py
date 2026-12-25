"""Keep the rolling publication journal small on disposable runners."""

import sys
from datetime import datetime
from pathlib import Path

from .core import DAY, UTC, rows


def retain(root, now, days=9):
    cutoff = str((now - days * DAY).date())
    latest = {}
    paths = set()
    county = root / "county"
    if not county.is_symlink():
        for file in county.glob("gfs-??????????.json"):
            if file.name < (now - days * DAY).strftime("gfs-%Y%m%d%H.json"):
                file.unlink()
    for kind, r, _ in rows(root):
        path = root / "days" / r["fetched_at"][:10] / (kind + ".jsonl")
        latest[kind, r.get("area")] = path
        if path.parent.name < cutoff:
            paths.add(path)
    # Keep the last known value even through a prolonged provider outage.
    for path in paths - set(latest.values()):
        path.unlink()


if __name__ == "__main__":
    retain(Path(sys.argv[1]), datetime.now(UTC))
