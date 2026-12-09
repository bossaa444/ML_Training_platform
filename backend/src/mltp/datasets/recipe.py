"""Recipes: an ordered list of cleaning steps that turn one dataset version into another.

A recipe is plain data (JSON) and is compiled into one SQL query made of chained CTEs, one per
step. Nothing is run while compiling, so the same compile step serves the preview, the saved
job and the check that tells the user which step is wrong.

Every row carries a hidden ``__rn`` (its position in the source file) through all the steps. The
result is always ordered by it, and steps that depend on order (forward fill, removing duplicates)
use it too, so the same recipe on the same data gives the same table every time.
"""

from pathlib import Path
from typing import Annotated, Any, Literal

from pydantic import BaseModel, Field

from mltp.datasets.formula import RESULT_TYPES, FormulaError, compile_formula
from mltp.datasets.query import Filter, QueryError, build_where, literal, quote

ROW_ID = "__rn"
DUP_ID = "__d"
MAX_STEPS = 50

TYPE_NAMES = {
    "integer": "BIGINT",
    "float": "DOUBLE",
    "text": "VARCHAR",
    "date": "DATE",
    "timestamp": "TIMESTAMP",
    "boolean": "BOOLEAN",
}
NUMERIC = (
    *("TINYINT", "SMALLINT", "INTEGER", "BIGINT", "HUGEINT"),
    *("UTINYINT", "USMALLINT", "UINTEGER", "UBIGINT", "UHUGEINT"),
    *("FLOAT", "DOUBLE", "DECIMAL", "REAL"),
)


class RecipeError(Exception):
    """A step cannot be compiled. ``step`` is its position (0-based), ``reason`` a short code."""

    def __init__(self, step: int, reason: str, detail: str = "") -> None:
        super().__init__(reason)
        self.step = step
        self.reason = reason
        self.detail = detail


# ---- the steps ------------------------------------------------------------------------------


class DropColumns(BaseModel):
    op: Literal["drop_columns"]
    columns: list[str] = Field(default_factory=list, max_length=2000)


class Cast(BaseModel):
    op: Literal["cast"]
    column: str = ""
    to: Literal["integer", "float", "text", "date", "timestamp", "boolean"] = "float"


class FillMissing(BaseModel):
    op: Literal["fill_missing"]
    column: str = ""
    method: Literal["value", "mean", "median", "previous"] = "value"
    value: str | None = Field(default=None, max_length=1000)


class FilterRows(BaseModel):
    op: Literal["filter"]
    conditions: list[Filter] = Field(default_factory=list, max_length=10)


class Dedupe(BaseModel):
    op: Literal["dedupe"]
    columns: list[str] = Field(default_factory=list, max_length=2000)  # empty: whole row


class Formula(BaseModel):
    op: Literal["formula"]
    name: str = Field(default="", max_length=128)
    expression: str = Field(default="", max_length=500)


Step = Annotated[
    DropColumns | Cast | FillMissing | FilterRows | Dedupe | Formula, Field(discriminator="op")
]


class Recipe(BaseModel):
    steps: list[Step] = Field(default_factory=list, max_length=MAX_STEPS)


# ---- compiling ------------------------------------------------------------------------------

Columns = list[dict[str, str]]


class Compiled(BaseModel):
    """The query for a recipe: ``sql`` is complete, ``params`` its ``?`` values in order."""

    sql: str
    params: list[str]
    columns: Columns
    schemas: list[Columns]  # the columns before each step, plus the final ones
    failed_at: int | None = None
    reason: str | None = None
    detail: str = ""


def _is_numeric(type_name: str) -> bool:
    return type_name.upper().startswith(NUMERIC)


def _require(step: int, columns: Columns, *names: str) -> None:
    known = {c["name"] for c in columns}
    for name in names:
        if not name:
            raise RecipeError(step, "missing_field")
        if name not in known:
            raise RecipeError(step, "unknown_column", name)


def _type_of(columns: Columns, name: str) -> str:
    return next(c["type"] for c in columns if c["name"] == name)


def _apply_step(
    index: int, step: Any, source: str, columns: Columns, params: list[str]
) -> tuple[str, Columns]:
    """The SELECT for one step reading from CTE ``source``, and the columns it produces."""
    if isinstance(step, DropColumns):
        if not step.columns:
            raise RecipeError(index, "missing_field")
        _require(index, columns, *step.columns)
        left = [c for c in columns if c["name"] not in set(step.columns)]
        if not left:
            raise RecipeError(index, "cannot_drop_every_column")
        names = ", ".join(quote(n) for n in step.columns)
        return f"SELECT * EXCLUDE ({names}) FROM {source}", left

    if isinstance(step, Cast):
        _require(index, columns, step.column)
        target = TYPE_NAMES[step.to]
        col = quote(step.column)
        out = [{**c, "type": target} if c["name"] == step.column else c for c in columns]
        return f"SELECT * REPLACE (TRY_CAST({col} AS {target}) AS {col}) FROM {source}", out

    if isinstance(step, FillMissing):
        _require(index, columns, step.column)
        col = quote(step.column)
        type_name = _type_of(columns, step.column)
        if step.method == "value":
            if step.value is None or step.value == "":
                raise RecipeError(index, "missing_field")
            params.append(step.value)
            expr = f"COALESCE({col}, CAST(? AS {type_name}))"
            return f"SELECT * REPLACE ({expr} AS {col}) FROM {source}", columns
        if step.method == "previous":
            window = f"ORDER BY {ROW_ID} ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW"
            expr = f"COALESCE({col}, last_value({col} IGNORE NULLS) OVER ({window}))"
            return f"SELECT * REPLACE ({expr} AS {col}) FROM {source}", columns
        if not _is_numeric(type_name):
            raise RecipeError(index, "needs_number", step.column)
        number = f"CAST({col} AS DOUBLE)"
        # The mean is summed in file order (ORDER BY inside the aggregate). Summing floats in
        # whatever order the threads finish gives a last digit that changes from run to run,
        # and the same recipe must give the same table every time.
        if step.method == "mean":
            fill = f"avg({number} ORDER BY {ROW_ID}) FILTER (WHERE isfinite({number}))"
        else:
            fill = f"median({number}) FILTER (WHERE isfinite({number}))"
        expr = f"COALESCE({number}, (SELECT {fill} FROM {source}))"
        out = [{**c, "type": "DOUBLE"} if c["name"] == step.column else c for c in columns]
        return f"SELECT * REPLACE ({expr} AS {col}) FROM {source}", out

    if isinstance(step, FilterRows):
        if not step.conditions:
            raise RecipeError(index, "missing_field")
        try:
            where, values = build_where(columns, step.conditions)
        except QueryError as error:
            reason = str(error.params.get("reason", "invalid_filter"))
            raise RecipeError(index, reason) from error
        params.extend(values)
        return f"SELECT * FROM {source}{where}", columns

    if isinstance(step, Dedupe):
        _require(index, columns, *step.columns)
        keys = step.columns or [c["name"] for c in columns]
        partition = ", ".join(quote(k) for k in keys)
        ranked = (
            f"SELECT *, row_number() OVER (PARTITION BY {partition} ORDER BY {ROW_ID}) "
            f"AS {DUP_ID} FROM {source}"
        )
        return f"SELECT * EXCLUDE ({DUP_ID}) FROM ({ranked}) WHERE {DUP_ID} = 1", columns

    if isinstance(step, Formula):
        name = step.name.strip()
        if not name or not step.expression.strip():
            raise RecipeError(index, "missing_field")
        if name in {c["name"] for c in columns} or name in (ROW_ID, DUP_ID):
            raise RecipeError(index, "name_exists", name)
        try:
            built = compile_formula(step.expression, columns)
        except FormulaError as error:
            raise RecipeError(index, f"formula_{error.reason}", error.detail) from error
        params.extend(built.params)
        target = RESULT_TYPES[built.kind]
        sql = f"SELECT *, CAST({built.sql} AS {target}) AS {quote(name)} FROM {source}"
        return sql, [*columns, {"name": name, "type": target}]

    raise RecipeError(index, "unknown_step")  # pragma: no cover - the model rejects it earlier


def compile_recipe(
    recipe: Recipe, parquet: Path, base: Columns, upto: int | None = None
) -> Compiled:
    """Compile the first ``upto`` steps (all of them if ``None``).

    If a step is wrong, the result still holds everything before it (``schemas``) and says which
    step failed and why, so the interface can show the problem where it is.
    """
    clash = [c["name"] for c in base if c["name"] in (ROW_ID, DUP_ID)]
    if clash:
        return Compiled(
            sql="",
            params=[],
            columns=base,
            schemas=[base],
            failed_at=0,
            reason="reserved_column_name",
            detail=clash[0],
        )

    count = len(recipe.steps) if upto is None else max(0, min(upto, len(recipe.steps)))
    params: list[str] = []
    ctes = [
        f"s0 AS (SELECT * EXCLUDE (file_row_number), file_row_number AS {ROW_ID} "
        f"FROM read_parquet({literal(parquet)}, file_row_number=true))"
    ]
    columns = base
    schemas: list[Columns] = [base]
    failed_at: int | None = None
    reason: str | None = None
    detail = ""
    applied = 0
    for index, step in enumerate(recipe.steps):
        try:
            select, columns_after = _apply_step(index, step, f"s{index}", columns, params)
        except RecipeError as error:
            failed_at, reason, detail = error.step, error.reason, error.detail
            break
        ctes.append(f"s{index + 1} AS ({select})")
        columns = columns_after
        schemas.append(columns)
        applied = index + 1
    # Only the steps up to ``count`` are in the query; the others are checked but not run.
    keep = min(count, applied)
    if keep < applied:
        ctes = ctes[: keep + 1]
        # parameters of the steps that were cut off must go too: recount from the kept steps
        params = _params_for(recipe, base, keep)
    names = ", ".join(quote(c["name"]) for c in schemas[keep])
    sql = f"WITH {', '.join(ctes)} SELECT {names} FROM s{keep} ORDER BY {ROW_ID}"
    return Compiled(
        sql=sql,
        params=params,
        columns=schemas[keep],
        schemas=schemas,
        failed_at=failed_at,
        reason=reason,
        detail=detail,
    )


def _params_for(recipe: Recipe, base: Columns, keep: int) -> list[str]:
    params: list[str] = []
    columns = base
    for index, step in enumerate(recipe.steps[:keep]):
        _, columns = _apply_step(index, step, f"s{index}", columns, params)
    return params
