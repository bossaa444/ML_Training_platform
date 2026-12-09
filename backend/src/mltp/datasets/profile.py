"""Column statistics for a dataset version.

Every number comes from DuckDB reading the Parquet file, so a profile of tens of millions of rows
never loads the data into Python. A first query gathers the counts and ranges of every column in a
single pass; histograms and most-common values then take one cheap single-column query each.
"""

import math
from collections.abc import Callable
from pathlib import Path
from typing import Any

from mltp.datasets.query import connect, literal, quote

BINS = 20
TOP_VALUES = 10
MAX_CORRELATION_COLUMNS = 30
# Up to this many rows the distinct counts and percentiles are exact; beyond it they are
# estimates, because an exact count of a huge column needs a lot of memory and time.
EXACT_LIMIT = 5_000_000
NUMERIC_PREFIXES = (
    "TINYINT",
    "SMALLINT",
    "INTEGER",
    "BIGINT",
    "HUGEINT",
    "UTINYINT",
    "USMALLINT",
    "UINTEGER",
    "UBIGINT",
    "UHUGEINT",
    "FLOAT",
    "DOUBLE",
    "DECIMAL",
    "REAL",
)
TEMPORAL_PREFIXES = ("DATE", "TIMESTAMP", "TIME")


class ProfileCancelled(Exception):  # noqa: N818
    pass


def kind_of(type_name: str) -> str:
    upper = type_name.upper()
    if upper == "BOOLEAN":
        return "boolean"
    if upper.startswith(NUMERIC_PREFIXES):
        return "numeric"
    if upper.startswith(TEMPORAL_PREFIXES):
        return "temporal"
    return "text"


def _number(value: Any) -> float | None:
    if value is None:
        return None
    number = float(value)
    return number if math.isfinite(number) else None


def _finite(name: str) -> str:
    """A numeric column as DOUBLE with NaN and infinity turned into NULL."""
    cast = f"CAST({quote(name)} AS DOUBLE)"
    return f"CASE WHEN isfinite({cast}) THEN {cast} END"


def compute_profile(
    parquet: Path,
    columns: list[dict[str, str]],
    *,
    memory_limit: str,
    threads: int | None,
    tmp_dir: Path,
    should_stop: Callable[[], bool] = lambda: False,
    on_progress: Callable[[float], None] | None = None,
    rows_hint: int | None = None,
) -> dict[str, Any]:
    source = f"read_parquet({literal(parquet)})"
    exact = rows_hint is not None and rows_hint <= EXACT_LIMIT
    distinct_fn = "count(DISTINCT {})" if exact else "approx_count_distinct({})"
    quantile_fn = (
        "quantile_cont({}, [0.25, 0.5, 0.75])"
        if exact
        else "approx_quantile({}, [0.25, 0.5, 0.75])"
    )
    con = connect(memory_limit, threads, tmp_dir)

    def check() -> None:
        if should_stop():
            raise ProfileCancelled

    def progress(fraction: float) -> None:
        if on_progress:
            on_progress(fraction)

    try:
        # ---- pass 1: counts and ranges for every column, one scan ------------------------
        parts: list[str] = ["count(*)"]
        for column in columns:
            name = quote(column["name"])
            kind = kind_of(column["type"])
            parts += [f"count({name})", distinct_fn.format(name)]
            if kind == "numeric":
                value = _finite(column["name"])
                parts += [
                    f"min({value})",
                    f"max({value})",
                    f"avg({value})",
                    f"stddev_samp({value})",
                    quantile_fn.format(value),
                ]
            elif kind == "temporal":
                parts += [f"CAST(min({name}) AS VARCHAR)", f"CAST(max({name}) AS VARCHAR)"]
        row = con.execute(f"SELECT {', '.join(parts)} FROM {source}").fetchone()  # noqa: S608
        if row is None:
            raise RuntimeError("the profile query returned nothing")
        total = int(row[0])
        cursor = 1
        out: list[dict[str, Any]] = []
        for column in columns:
            kind = kind_of(column["type"])
            non_null = int(row[cursor])
            distinct = int(row[cursor + 1])
            cursor += 2
            item: dict[str, Any] = {
                "name": column["name"],
                "type": column["type"],
                "kind": kind,
                "count": non_null,
                "nulls": total - non_null,
                "null_ratio": (total - non_null) / total if total else 0.0,
                "distinct": min(distinct, non_null),
            }
            if kind == "numeric":
                quartiles = row[cursor + 4] or [None, None, None]
                item |= {
                    "min": _number(row[cursor]),
                    "max": _number(row[cursor + 1]),
                    "mean": _number(row[cursor + 2]),
                    "std": _number(row[cursor + 3]),
                    "q25": _number(quartiles[0]),
                    "median": _number(quartiles[1]),
                    "q75": _number(quartiles[2]),
                }
                cursor += 5
            elif kind == "temporal":
                item |= {"min": row[cursor], "max": row[cursor + 1]}
                cursor += 2
            out.append(item)
        progress(0.3)
        check()

        # ---- pass 2: histogram or most common values, one column at a time --------------
        for number, item in enumerate(out):
            check()
            name = quote(item["name"])
            if item["kind"] == "numeric" and item["min"] is not None and item["max"] is not None:
                item["histogram"] = _histogram(con, source, item)
            elif item["kind"] in ("text", "boolean") and item["count"] > 0:
                top = con.execute(
                    f"SELECT CAST({name} AS VARCHAR), count(*) AS n FROM {source} "  # noqa: S608
                    f"WHERE {name} IS NOT NULL GROUP BY 1 ORDER BY n DESC, 1 LIMIT {TOP_VALUES}"
                ).fetchall()
                item["top"] = [{"value": str(v)[:200], "count": int(n)} for v, n in top]
            progress(0.3 + 0.6 * (number + 1) / len(out))

        # ---- correlation between numeric columns -----------------------------------------
        numeric = [c for c in out if c["kind"] == "numeric" and c["distinct"] > 1]
        correlation = _correlation(con, source, numeric[:MAX_CORRELATION_COLUMNS])
        if correlation is not None:
            correlation["truncated"] = len(numeric) > MAX_CORRELATION_COLUMNS
        progress(1.0)
        return {"rows": total, "exact": exact, "columns": out, "correlation": correlation}
    except Exception as error:
        if should_stop():
            raise ProfileCancelled from error
        raise
    finally:
        con.close()


def _histogram(con: Any, source: str, item: dict[str, Any]) -> dict[str, Any]:
    low, high = item["min"], item["max"]
    value = _finite(item["name"])
    if high <= low:
        return {"edges": [low, high], "counts": [item["count"]]}
    width = (high - low) / BINS
    rows = con.execute(
        "SELECT b, count(*) FROM ("  # noqa: S608
        f"SELECT least(CAST(floor(({value} - {low!r}) / {width!r}) AS INTEGER), {BINS - 1}) AS b "
        f"FROM {source} WHERE {value} IS NOT NULL) GROUP BY b"
    ).fetchall()
    counts = [0] * BINS
    for bucket, n in rows:
        counts[max(0, min(BINS - 1, int(bucket)))] += int(n)
    return {"edges": [low + width * i for i in range(BINS + 1)], "counts": counts}


def _correlation(con: Any, source: str, numeric: list[dict[str, Any]]) -> dict[str, Any] | None:
    if len(numeric) < 2:
        return None
    exprs = [_finite(c["name"]) for c in numeric]
    pairs = [
        f"corr({exprs[i]}, {exprs[j]})"
        for i in range(len(numeric))
        for j in range(i + 1, len(numeric))
    ]
    row = con.execute(f"SELECT {', '.join(pairs)} FROM {source}").fetchone()  # noqa: S608
    size = len(numeric)
    matrix: list[list[float | None]] = [
        [1.0 if i == j else None for j in range(size)] for i in range(size)
    ]
    index = 0
    for i in range(size):
        for j in range(i + 1, size):
            value = _number(row[index]) if row else None
            matrix[i][j] = matrix[j][i] = value
            index += 1
    return {"columns": [c["name"] for c in numeric], "matrix": matrix}
