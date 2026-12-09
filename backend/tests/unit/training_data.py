"""A small table and run specification shared by the training tests."""

from pathlib import Path
from typing import Any

import duckdb

from mltp.datasets.parquet import describe_parquet
from mltp.training.catalog import resolve_params
from mltp.training.spec import TrainSpec

# Keeps every model quick: a few trees, few rounds, few epochs.
SMALL: dict[str, dict[str, Any]] = {
    "random_forest": {"n_estimators": 20},
    "extra_trees": {"n_estimators": 20},
    "gradient_boosting": {"n_estimators": 20},
    "adaboost": {"n_estimators": 20},
    "xgboost": {"n_estimators": 20},
    "lightgbm": {"n_estimators": 20},
    "catboost": {"iterations": 20},
    "neural_network": {"hidden_layers": [16], "epochs": 40},
}


def make_table(path: Path, rows: int = 600) -> None:
    """Numbers that drive both targets, a text column, a date, gaps, and a few useless columns."""
    con = duckdb.connect()
    con.execute(
        f"""COPY (
            SELECT
              i AS id,
              (i * 7919 % 1000) / 100.0 AS x1,
              CASE WHEN i % 17 = 0 THEN NULL ELSE (i * 104729 % 1000) / 100.0 END AS x2,
              ['red', 'green', 'blue'][1 + i % 3] AS color,
              CASE WHEN i % 23 = 0 THEN NULL ELSE ['north', 'south'][1 + i % 2] END AS site,
              TIMESTAMP '2026-01-01 00:00:00' + to_hours(i) AS seen,
              'same' AS constant,
              'row-' || i AS code,
              CASE WHEN (i * 7919 % 1000) / 100.0 > 5 THEN 'high'
                   WHEN (i * 7919 % 1000) / 100.0 > 2 THEN 'mid' ELSE 'low' END AS label,
              CASE WHEN (i * 7919 % 1000) / 100.0 > 4 THEN 'yes' ELSE 'no' END AS flag,
              3 * (i * 7919 % 1000) / 100.0 + 0.5 * (i % 3) + (i % 5) * 0.1 AS y
            FROM range(1, {rows + 1}) t(i)
        ) TO '{path.as_posix()}' (FORMAT parquet)"""  # noqa: S608 - fixed test data
    )
    con.close()


def make_spec(
    tmp_path: Path,
    model: str,
    task: str,
    *,
    parquet: Path | None = None,
    target: str | None = None,
    features: list[str] | None = None,
    params: dict[str, Any] | None = None,
    seed: int = 7,
    budget: int = 2 * 1024**3,
    device: str = "cpu",
    name: str = "run",
) -> TrainSpec:
    source = parquet or tmp_path / "table.parquet"
    if not source.exists():
        make_table(source)
    rows, columns = describe_parquet(source)
    goal = target or ("label" if task == "classification" else "y")
    names = [c["name"] for c in columns]
    chosen = features or [n for n in names if n not in (goal, "label", "flag", "y")]
    return TrainSpec(
        parquet_path=str(source),
        columns=columns,
        total_rows=rows,
        target=goal,
        features=chosen,
        task=task,  # type: ignore[arg-type]
        model_id=model,
        params=resolve_params(model, task, {**SMALL.get(model, {}), **(params or {})}),
        test_size=0.25,
        seed=seed,
        memory_budget_bytes=budget,
        device=device,  # type: ignore[arg-type]
        n_jobs=2,
        out_dir=str(tmp_path / name),
    )


def read_frame(path: str | Path) -> Any:
    """A Parquet file as a pandas table, read with DuckDB (pandas itself would need pyarrow)."""
    con = duckdb.connect()
    try:
        return con.execute(f"SELECT * FROM read_parquet('{Path(path).as_posix()}')").df()  # noqa: S608
    finally:
        con.close()


def quiet(*_: object) -> None:
    """A progress callback that ignores everything."""
