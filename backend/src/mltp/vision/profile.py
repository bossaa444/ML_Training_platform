"""Statistics for an image dataset, computed from its Manifest."""

import re
from pathlib import Path
from typing import Any

import duckdb

_FORMATS = {"jpg": "jpeg", "jpeg": "jpeg", "png": "png", "bmp": "bmp", "webp": "webp"}
_SKIPPED = re.compile(r"^image\.skipped\.(?P<reason>.+):(?P<count>\d+)$")


def skipped_from_warnings(warnings: list[str]) -> dict[str, int]:
    """``image.skipped.<reason>:<count>`` warnings written by the import, as a dict."""
    found: dict[str, int] = {}
    for warning in warnings:
        match = _SKIPPED.match(warning)
        if match:
            found[match["reason"]] = int(match["count"])
    return found


def _stats(row: tuple[Any, ...]) -> dict[str, float | int | None]:
    low, high, mean, median = row
    return {
        "min": None if low is None else int(low),
        "max": None if high is None else int(high),
        "mean": None if mean is None else round(float(mean), 2),
        "median": None if median is None else float(median),
    }


def compute_image_profile(manifest_path: Path, warnings: list[str] | None = None) -> dict[str, Any]:
    """Counts per class, width/height statistics and file formats of the Manifest."""
    source = manifest_path.as_posix().replace("'", "''")
    con = duckdb.connect()
    try:
        table = f"read_parquet('{source}')"
        images, labeled_count = con.execute(
            f"SELECT count(*), count(label) FROM {table}"  # noqa: S608
        ).fetchone() or (0, 0)
        classes = con.execute(
            f"SELECT label, count(*) FROM {table} "  # noqa: S608
            "WHERE label IS NOT NULL GROUP BY label ORDER BY label"
        ).fetchall()
        dims: dict[str, dict[str, float | int | None]] = {}
        for column in ("width", "height"):
            row = con.execute(
                f"SELECT min({column}), max({column}), avg({column}), median({column}) "  # noqa: S608
                f"FROM {table}"
            ).fetchone()
            dims[column] = _stats(row or (None, None, None, None))
        extensions = con.execute(
            f"SELECT lower(regexp_extract(path, '\\.([^./]+)$', 1)), count(*) "  # noqa: S608
            f"FROM {table} GROUP BY 1"
        ).fetchall()
    finally:
        con.close()
    formats: dict[str, int] = {}
    for extension, count in extensions:
        name = _FORMATS.get(extension, extension or "unknown")
        formats[name] = formats.get(name, 0) + int(count)
    return {
        "kind": "image",
        "images": int(images),
        "labeled": bool(labeled_count),
        "classes": [{"label": label, "count": int(count)} for label, count in classes],
        "width": dims["width"],
        "height": dims["height"],
        "formats": dict(sorted(formats.items())),
        "skipped": skipped_from_warnings(warnings or []),
    }
