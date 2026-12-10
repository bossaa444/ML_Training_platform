"""Reading the training table: which columns can be used, how many rows fit, and the rows."""

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pandas as pd

from mltp.datasets.profile import kind_of
from mltp.datasets.query import connect, literal, quote
from mltp.training.catalog import CLASSIFICATION
from mltp.training.errors import TrainError
from mltp.training.spec import TrainSpec

ROW_ID = "__rn"
LABEL = "__y"
MIN_ROWS = 20
MAX_CLASSES = 200
BYTES_PER_CELL = 8
# Memory use is several times the raw table: the copy split into train and test, the encoded
# columns, and the model's own working space. Measured on a one-million-row table, a run took
# about 1.2 KB per row for 26 encoded columns, which is what this factor reproduces.
OVERHEAD = 6
DATE_PART_COLUMNS = 5  # year, month, day, weekday, hour
MAX_ONE_HOT = 30  # the most columns one text column becomes (see pipeline.MAX_CATEGORIES)
MIN_SAMPLE_ROWS = 10_000
ID_LIKE_DISTINCT = 50
ID_LIKE_SHARE = 0.5

TEXT_TYPES = ("VARCHAR", "TEXT", "STRING", "CHAR", "BPCHAR", "UUID", "ENUM")


@dataclass
class Dropped:
    name: str
    reason: str


@dataclass
class Loaded:
    frame: pd.DataFrame
    target: pd.Series
    numeric: list[str]
    categorical: list[str]
    datetime: list[str]
    dropped: list[Dropped] = field(default_factory=list)
    info: dict[str, Any] = field(default_factory=dict)


def column_role(type_name: str) -> str | None:
    """``numeric``, ``categorical`` or ``datetime`` for a column type, or ``None`` if unusable."""
    kind = kind_of(type_name)
    upper = type_name.upper()
    if kind in ("numeric", "boolean"):
        return "numeric"
    if kind == "temporal":
        return (
            None if upper.startswith("TIME") and not upper.startswith("TIMESTAMP") else "datetime"
        )
    return "categorical" if upper.startswith(TEXT_TYPES) else None


def feature_width(roles: dict[str, str], distinct: dict[str, int]) -> int:
    """How many numeric columns the features turn into: a number is one, a date is five and a
    text column is one for each of its values (up to 30)."""
    width = 0
    for name, role in roles.items():
        if role == "numeric":
            width += 1
        elif role == "datetime":
            width += DATE_PART_COLUMNS
        else:
            width += min(max(distinct.get(name, MAX_ONE_HOT), 1), MAX_ONE_HOT)
    return width


def estimate_bytes(rows: int, width: int) -> int:
    return rows * max(width, 1) * BYTES_PER_CELL * OVERHEAD


def sample_fraction(rows: int, width: int, budget: int) -> float | None:
    """The share of rows to train on if the whole table would not fit in ``budget``, else None."""
    needed = estimate_bytes(rows, width)
    if needed <= budget:
        return None
    keep = max(MIN_SAMPLE_ROWS, int(rows * budget / needed))
    return None if keep >= rows else keep / rows


def select_column(name: str, role: str) -> str:
    col = quote(name)
    if role == "numeric":
        # NaN and infinity are not numbers a model can learn from: treat them as missing
        return f"CASE WHEN isfinite(CAST({col} AS DOUBLE)) THEN CAST({col} AS DOUBLE) END AS {col}"
    if role == "datetime":
        return f"CAST({col} AS TIMESTAMP) AS {col}"
    return f"CAST({col} AS VARCHAR) AS {col}"


def plan_columns(
    columns: list[dict[str, str]], target: str, requested: list[str]
) -> tuple[dict[str, str], list[Dropped]]:
    """Feature column -> role, and the requested columns that cannot be used."""
    types = {c["name"]: c["type"] for c in columns}
    roles: dict[str, str] = {}
    dropped: list[Dropped] = []
    for name in requested:
        if name == target or name not in types:
            continue
        role = column_role(types[name])
        if role is None:
            dropped.append(Dropped(name, "unsupported_type"))
        else:
            roles[name] = role
    return roles, dropped


def load_training_frame(spec: TrainSpec) -> Loaded:
    """The rows to train on, in file order, with a stratified sample if the table is too big."""
    roles, dropped = plan_columns(spec.columns, spec.target, spec.features)
    if not roles:
        raise TrainError("training.no_features")

    target_type = next(c["type"] for c in spec.columns if c["name"] == spec.target)
    is_class = spec.task == CLASSIFICATION
    target_col = quote(spec.target)
    if is_class:
        label_sql = f"CAST({target_col} AS VARCHAR)"
        keep = f"{target_col} IS NOT NULL"
    else:
        if kind_of(target_type) != "numeric":
            raise TrainError("training.target_not_numeric", {"column": spec.target})
        label_sql = f"CAST({target_col} AS DOUBLE)"
        keep = f"{target_col} IS NOT NULL AND isfinite(CAST({target_col} AS DOUBLE))"

    parquet = Path(spec.parquet_path)
    source = f"read_parquet({literal(parquet)}, file_row_number=true)"
    con = connect("1GB", spec.n_jobs, parquet.parent)
    try:
        usable = con.execute(f"SELECT count(*) FROM {source} WHERE {keep}").fetchone()  # noqa: S608
        rows = int(usable[0]) if usable else 0
        if rows < MIN_ROWS:
            raise TrainError("training.too_few_rows", {"rows": rows, "min": MIN_ROWS})

        text = [n for n, r in roles.items() if r == "categorical"]
        distinct: dict[str, int] = {}
        if text:
            counts = con.execute(
                "SELECT "  # noqa: S608
                + ", ".join(f"approx_count_distinct({quote(n)})" for n in text)
                + f" FROM {source} WHERE {keep}"
            ).fetchone()
            distinct = dict(zip(text, (int(c) for c in counts or ()), strict=False))
        fraction = sample_fraction(rows, feature_width(roles, distinct), spec.memory_budget_bytes)
        selected = ", ".join(select_column(n, r) for n, r in roles.items())
        base = (
            f"SELECT file_row_number AS {ROW_ID}, {label_sql} AS {LABEL}, {selected} "  # noqa: S608
            f"FROM {source} WHERE {keep}"
        )
        if fraction is None:
            sql = f"{base} ORDER BY {ROW_ID}"
        else:
            # Same share of every class, picked by a hash of the row number and the seed, so the
            # same seed always picks the same rows. A regression target is sampled the same way
            # without the grouping.
            group = f"PARTITION BY {LABEL}" if is_class else ""
            sql = (
                f"SELECT * EXCLUDE (__pick, __size) FROM ("  # noqa: S608
                f"SELECT *, row_number() OVER ({group} ORDER BY hash({ROW_ID} + {spec.seed})) "
                f"AS __pick, count(*) OVER ({group}) AS __size FROM ({base})) "
                f"WHERE __pick <= ceil(__size * {fraction!r}) ORDER BY {ROW_ID}"
            )
        frame = con.execute(sql).df()
    finally:
        con.close()

    target = frame.pop(LABEL)
    frame.pop(ROW_ID)
    info: dict[str, Any] = {
        "rows_total": spec.total_rows,
        "rows_usable": rows,
        "rows_without_target": max(0, spec.total_rows - rows),
        "rows_used": len(frame),
        "sampled": fraction is not None,
        "sample_fraction": fraction,
        "sample_method": ("stratified" if is_class else "random") if fraction else None,
    }
    loaded = Loaded(frame, target, [], [], [], dropped, info)
    _sort_columns(loaded, roles)
    if is_class:
        classes = target.nunique()
        if classes < 2:
            raise TrainError("training.target_single_class")
        if classes > MAX_CLASSES:
            raise TrainError("training.too_many_classes", {"classes": int(classes)})
    if not loaded.numeric and not loaded.categorical and not loaded.datetime:
        raise TrainError("training.no_features")
    return loaded


def _sort_columns(loaded: Loaded, roles: dict[str, str]) -> None:
    """Sort columns into kinds and drop the ones that cannot help: empty, constant, ID-like."""
    frame = loaded.frame
    rows = max(len(frame), 1)
    for name, role in roles.items():
        series = frame[name]
        distinct = int(series.nunique(dropna=True))
        if distinct == 0:
            loaded.dropped.append(Dropped(name, "all_empty"))
        elif distinct == 1 and not series.isna().any():
            loaded.dropped.append(Dropped(name, "constant"))
        elif (
            role == "categorical"
            and distinct > ID_LIKE_DISTINCT
            and distinct > rows * ID_LIKE_SHARE
        ):
            loaded.dropped.append(Dropped(name, "id_like"))
        elif role == "numeric":
            loaded.numeric.append(name)
        elif role == "datetime":
            loaded.datetime.append(name)
        else:
            loaded.categorical.append(name)
    kept = loaded.numeric + loaded.categorical + loaded.datetime
    loaded.frame = frame[[n for n in roles if n in kept]].copy()
    for name in loaded.categorical:
        # a missing text value is NaN, which is what the imputer expects
        column = loaded.frame[name].astype(object)
        loaded.frame[name] = column.where(column.notna(), float("nan"))
