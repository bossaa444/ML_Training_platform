"""A safe copy of the metadata database, made while the tool is running.

The datasets and models are plain files under the data folder, so a backup of the data folder
needs the copy this makes (not a raw copy of ``metadata.db``, which can be mid-write).

    python -m mltp.housekeeping.backup --keep 14
"""

import argparse
import sqlite3
from datetime import datetime
from pathlib import Path

from mltp.settings import get_settings


def backup_database(
    source: Path, target_dir: Path, keep: int = 14, *, now: datetime | None = None
) -> Path:
    """Copy ``source`` to ``target_dir/metadata-<time>.db`` and keep only the newest ``keep``."""
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = (now or datetime.now()).strftime("%Y%m%d-%H%M%S")
    target = target_dir / f"metadata-{stamp}.db"
    origin = sqlite3.connect(f"file:{source.as_posix()}?mode=ro", uri=True, timeout=30)
    copy = sqlite3.connect(target)
    try:
        origin.backup(copy)  # SQLite's own online backup: consistent even while others write
    finally:
        copy.close()
        origin.close()
    for old in sorted(target_dir.glob("metadata-*.db"), reverse=True)[max(keep, 1) :]:
        old.unlink(missing_ok=True)
    return target


def main() -> None:
    settings = get_settings()
    parser = argparse.ArgumentParser(description="Back up the metadata database.")
    parser.add_argument("--out", type=Path, default=settings.data_dir / "backups")
    parser.add_argument("--keep", type=int, default=14, help="how many copies to keep")
    args = parser.parse_args()
    print(backup_database(settings.db_path, args.out, args.keep))  # noqa: T201


if __name__ == "__main__":
    main()
