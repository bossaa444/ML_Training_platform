"""Read a page of rows from a dataset's Parquet file, sorted and filtered.

Nothing the user sends is pasted into SQL. Column names are checked against the dataset's own
column list and quoted; values travel as query parameters. The only text inserted besides a
quoted name is a type name taken from the dataset's own schema, and that is checked against a
strict pattern as well.
"""

import math
import re
import threading
from datetime import date, datetime, time
from decimal import Decimal
from pathlib import Path
from typing import Any, Literal

import duckdb
from pydantic import BaseModel, Field

MAX_PAGE = 500
MAX_FILTERS = 10
CELL_LIMIT = 2000  # characters kept from one text cell, so one huge value cannot bloat a page

Op = Literal["eq", "ne", "gt", "ge", "lt", "le", "contains", "is_null", "not_null"]

_COMPARE: dict[str, str] = {"eq": "=", "ne": "<>", "gt": ">", "ge": ">=", "lt": "<", "le": "<="}
_TYPE_NAME = re.compile(r"^[A-Z][A-Z0-9_ ]*(\(\d{1,2}(,\s?\d{1,2})?\))?$")


class QueryError(Exception):
    """The request cannot be run. ``code`` is an API error code the frontend translates."""

    def __init__(self, code: str, params: dict[str, Any] | None = None) -> None:
        super().__init__(code)
        self.code = code
        self.params = params or {}


class Filter(BaseModel):
    column: str = Field(max_length=512)
    op: Op
    value: str | None = Field(default=None, max_length=1000)


def quote(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def literal(path: Path) -> str:
    return "'" + path.as_posix().replace("'", "''") + "'"


def build_where(columns: list[dict[str, str]], filters: list[Filter]) -> tuple[str, list[str]]:
    """The WHERE clause and its parameters for ``filters``."""
    if len(filters) > MAX_FILTERS:
        raise QueryError("dataset.filter_invalid", {"reason": "too_many"})
    types = {c["name"]: c["type"] for c in columns}
    clauses: list[str] = []
    values: list[str] = []
    for item in filters:
        if item.column not in types:
            raise QueryError("dataset.filter_invalid", {"reason": "unknown_column"})
        name = quote(item.column)
        if item.op == "is_null":
            clauses.append(f"{name} IS NULL")
        elif item.op == "not_null":
            clauses.append(f"{name} IS NOT NULL")
        elif item.value is None:
            raise QueryError("dataset.filter_invalid", {"reason": "missing_value"})
        elif item.op == "contains":
            clauses.append(f"contains(lower(CAST({name} AS VARCHAR)), lower(?))")
            values.append(item.value)
        else:
            type_name = types[item.column]
            if not _TYPE_NAME.match(type_name):
                raise QueryError("dataset.filter_invalid", {"reason": "unsupported_type"})
            clauses.append(f"{name} {_COMPARE[item.op]} CAST(? AS {type_name})")
            values.append(item.value)
    return (" WHERE " + " AND ".join(clauses)) if clauses else "", values


def json_value(value: Any) -> Any:
    """A cell as JSON can carry it."""
    if value is None or isinstance(value, bool | int):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, datetime):
        return value.isoformat(sep=" ")
    if isinstance(value, date | time):
        return value.isoformat()
    if isinstance(value, bytes | bytearray | memoryview):
        return bytes(value).hex()[:CELL_LIMIT]
    text = str(value)
    return text if len(text) <= CELL_LIMIT else text[:CELL_LIMIT] + "…"


def connect(memory_limit: str, threads: int | None, tmp_dir: Path) -> duckdb.DuckDBPyConnection:
    config: dict[str, Any] = {"memory_limit": memory_limit, "temp_directory": str(tmp_dir)}
    if threads:
        config["threads"] = str(threads)
    return duckdb.connect(":memory:", config=config)


class Page(BaseModel):
    columns: list[str]
    rows: list[list[Any]]
    total: int


def fetch_page(
    parquet: Path,
    columns: list[dict[str, str]],
    *,
    offset: int,
    limit: int,
    sort: str | None = None,
    descending: bool = False,
    filters: list[Filter] | None = None,
    known_total: int | None = None,
    memory_limit: str = "1GB",
    threads: int | None = None,
    tmp_dir: Path | None = None,
    timeout_seconds: float = 20.0,
) -> Page:
    """One page of rows. ``known_total`` skips the count when nothing is filtered."""
    names = [c["name"] for c in columns]
    if sort is not None and sort not in names:
        raise QueryError("dataset.sort_invalid")
    where, values = build_where(columns, filters or [])
    limit = max(1, min(limit, MAX_PAGE))
    offset = max(0, offset)

    # file_row_number is the tie-breaker that keeps pages stable and in file order.
    order = "file_row_number"
    if sort is not None:
        order = f"{quote(sort)} {'DESC' if descending else 'ASC'} NULLS LAST, file_row_number"
    select_list = ", ".join(quote(n) for n in names)
    source = f"read_parquet({literal(parquet)}, file_row_number=true)"
    page_sql = (
        f"SELECT {select_list} FROM {source}{where} "  # noqa: S608
        f"ORDER BY {order} LIMIT {limit} OFFSET {offset}"
    )

    con = connect(memory_limit, threads, tmp_dir or parquet.parent)
    timer = threading.Timer(timeout_seconds, con.interrupt)
    timer.start()
    try:
        rows = con.execute(page_sql, values).fetchall()
        if known_total is not None and not where:
            total = known_total
        else:
            count_sql = f"SELECT count(*) FROM {source}{where}"  # noqa: S608
            total = int(con.execute(count_sql, values).fetchone()[0])  # type: ignore[index]
    except duckdb.InterruptException as error:
        raise QueryError("dataset.query_timeout", {"seconds": timeout_seconds}) from error
    except duckdb.ConversionException as error:
        raise QueryError("dataset.filter_invalid", {"reason": "bad_value"}) from error
    finally:
        timer.cancel()
        con.close()
    return Page(columns=names, rows=[[json_value(v) for v in row] for row in rows], total=total)
