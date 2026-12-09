"""Preview a recipe: the first rows after each step, plus where it goes wrong."""

import threading
from pathlib import Path
from typing import Any

import duckdb
from pydantic import BaseModel

from mltp.datasets.query import connect, json_value
from mltp.datasets.recipe import Columns, FillMissing, Recipe, compile_recipe

PREVIEW_ROWS = 100


class StepProblem(BaseModel):
    step: int | None  # position of the step, or None if it is not tied to one
    reason: str
    detail: str = ""


class Preview(BaseModel):
    schemas: list[Columns]  # columns going into each step, then the final ones
    problem: StepProblem | None
    shown_after: int  # how many steps the rows below include
    columns: Columns
    rows: list[list[Any]]
    total: int | None


def bad_fill_value(
    con: duckdb.DuckDBPyConnection, recipe: Recipe, schemas: list[Columns]
) -> StepProblem | None:
    """A fill value that does not fit its column ("abc" for a number) is caught here, with the
    step it belongs to, instead of failing the whole query later."""
    for index, step in enumerate(recipe.steps[: len(schemas) - 1]):
        if isinstance(step, FillMissing) and step.method == "value" and step.value is not None:
            type_name = next(c["type"] for c in schemas[index] if c["name"] == step.column)
            try:
                con.execute(f"SELECT CAST(? AS {type_name})", [step.value])  # noqa: S608
            except duckdb.Error:
                return StepProblem(step=index, reason="bad_value", detail=step.value)
    return None


def first_problem(*found: StepProblem | None) -> StepProblem | None:
    """The problem on the earliest step."""
    real = [p for p in found if p is not None]
    return min(real, key=lambda p: -1 if p.step is None else p.step) if real else None


def validate_recipe(
    parquet: Path, base: Columns, recipe: Recipe, tmp_dir: Path | None = None
) -> StepProblem | None:
    """The first problem in the whole recipe, or ``None`` if it can be saved and run."""
    if not recipe.steps:
        return StepProblem(step=None, reason="no_steps")
    compiled = compile_recipe(recipe, parquet, base)
    found = (
        StepProblem(step=compiled.failed_at, reason=compiled.reason, detail=compiled.detail)
        if compiled.failed_at is not None and compiled.reason
        else None
    )
    con = connect("256MB", 1, tmp_dir or parquet.parent)
    try:
        return first_problem(found, bad_fill_value(con, recipe, compiled.schemas))
    finally:
        con.close()


def preview_recipe(
    parquet: Path,
    base: Columns,
    recipe: Recipe,
    *,
    upto: int | None,
    limit: int = PREVIEW_ROWS,
    memory_limit: str = "1GB",
    threads: int | None = None,
    tmp_dir: Path | None = None,
    timeout_seconds: float = 30.0,
) -> Preview:
    """Rows after the first ``upto`` steps (all if ``None``).

    If a step is wrong, the rows stop at the step before it and ``problem`` says which step to
    fix. Steps after the one being previewed are checked too, so the list can mark them.
    """
    wanted = len(recipe.steps) if upto is None else max(0, min(upto, len(recipe.steps)))
    compiled = compile_recipe(recipe, parquet, base, wanted)
    compile_problem = (
        StepProblem(step=compiled.failed_at, reason=compiled.reason, detail=compiled.detail)
        if compiled.failed_at is not None and compiled.reason
        else None
    )
    shown = min(wanted, len(compiled.schemas) - 1)

    con = connect(memory_limit, threads, tmp_dir or parquet.parent)
    timer = threading.Timer(timeout_seconds, con.interrupt)
    timer.start()
    problem = compile_problem
    rows: list[tuple[Any, ...]] = []
    total: int | None = None
    try:
        problem = first_problem(compile_problem, bad_fill_value(con, recipe, compiled.schemas))
        if problem is not None and problem.step is not None and problem.step < shown:
            shown = problem.step
            compiled = compile_recipe(recipe, parquet, base, shown)
        if compiled.sql:
            rows = con.execute(f"{compiled.sql} LIMIT {int(limit)}", compiled.params).fetchall()  # noqa: S608
            counted = con.execute(
                f"SELECT count(*) FROM ({compiled.sql})",  # noqa: S608
                compiled.params,
            ).fetchone()
            total = int(counted[0]) if counted else None
    except duckdb.InterruptException:
        problem = StepProblem(step=None, reason="timeout")
    except duckdb.Error as error:
        detail = " ".join(str(error).split())[:300]
        problem = StepProblem(step=None, reason="runtime", detail=detail)
    finally:
        timer.cancel()
        con.close()
    return Preview(
        schemas=compiled.schemas,
        problem=problem,
        shown_after=shown,
        columns=compiled.columns,
        rows=[[json_value(v) for v in row] for row in rows],
        total=total,
    )
