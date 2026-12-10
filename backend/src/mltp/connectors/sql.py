"""Read a table from another database, read-only, in pieces."""

import re
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Literal
from urllib.parse import quote

import pandas as pd
from pydantic import BaseModel, Field
from sqlalchemy import URL, Connection, create_engine, text
from sqlalchemy.pool import NullPool

from mltp.connectors.errors import ConnectorError
from mltp.connectors.files import DATABASE_SUFFIXES, resolve_inside

Dialect = Literal["postgresql", "mysql", "mssql", "sqlite"]

# Driver per dialect. They are optional installs (see pyproject.toml, "connectors"), except
# SQLite, which Python ships with.
DRIVERS: dict[str, str] = {
    "postgresql": "postgresql+psycopg",
    "mysql": "mysql+pymysql",
    "mssql": "mssql+pyodbc",
}
DEFAULT_PORTS = {"postgresql": 5432, "mysql": 3306, "mssql": 1433}
MAX_QUERY_LENGTH = 20_000

# Words that change data or the server. A query that holds any of them is refused, even where the
# database would also refuse it: the check is cheap and the cost of missing one is not.
FORBIDDEN = frozenset(
    [
        "insert",
        "update",
        "delete",
        "drop",
        "alter",
        "create",
        "truncate",
        "grant",
        "revoke",
        "merge",
        "exec",
        "execute",
        "call",
        "into",
        "attach",
        "detach",
        "pragma",
        "vacuum",
        "copy",
        "begin",
        "commit",
        "rollback",
    ]
)

_COMMENTS = re.compile(r"--[^\n]*|/\*.*?\*/", re.DOTALL)
_QUOTED = re.compile(r"'(?:[^']|'')*'|\"(?:[^\"]|\"\")*\"|`[^`]*`|\[[^\]]*\]")
_WORDS = re.compile(r"[a-z_][a-z0-9_]*")


class DatabaseConfig(BaseModel):
    dialect: Dialect
    host: str | None = Field(default=None, max_length=255)
    port: int | None = Field(default=None, ge=1, le=65535)
    database: str = Field(min_length=1, max_length=1000)  # a file path for SQLite
    username: str | None = Field(default=None, max_length=255)
    root: int = Field(default=0, ge=0)  # SQLite only: which allowed folder holds the file
    query: str = Field(min_length=1, max_length=MAX_QUERY_LENGTH)


def check_select(query: str) -> str:
    """The query without a trailing ``;``, if it is a single read-only ``SELECT``.

    Comments and quoted text are cut out first, so ``SELECT 'drop table x'`` passes and
    ``SELECT 1; DROP TABLE x`` does not.
    """
    cleaned = _QUOTED.sub("''", _COMMENTS.sub(" ", query)).strip()
    cleaned = cleaned.rstrip(";").strip()
    if ";" in cleaned:
        raise ConnectorError("connector.query_not_read_only", {"reason": "several_statements"})
    words = _WORDS.findall(cleaned.lower())
    if not words or words[0] not in ("select", "with"):
        raise ConnectorError("connector.query_not_read_only", {"reason": "not_select"})
    bad = sorted(set(words) & FORBIDDEN)
    if bad:
        raise ConnectorError(
            "connector.query_not_read_only", {"reason": "forbidden", "word": bad[0]}
        )
    return query.strip().rstrip(";").strip()


def check_config(config: DatabaseConfig, roots: list[Path]) -> None:
    """Everything that can be checked without connecting."""
    check_select(config.query)
    if config.dialect == "sqlite":
        resolve_inside(roots, config.root, config.database, DATABASE_SUFFIXES)
    elif not config.host:
        raise ConnectorError("connector.host_required")


@contextmanager
def open_readonly(
    config: DatabaseConfig, password: str | None, roots: list[Path], timeout: float
) -> Iterator[Connection]:
    """A connection that cannot write, as far as the database lets us ask."""
    if config.dialect == "sqlite":
        path = resolve_inside(roots, config.root, config.database, DATABASE_SUFFIXES)
        uri = f"file:{quote(path.as_posix(), safe='/:')}?mode=ro"
        engine = create_engine(
            "sqlite://",
            creator=lambda: sqlite3.connect(uri, uri=True, timeout=timeout),
            poolclass=NullPool,
        )
    else:
        url = URL.create(
            DRIVERS[config.dialect],
            username=config.username,
            password=password,
            host=config.host,
            port=config.port or DEFAULT_PORTS[config.dialect],
            database=config.database,
        )
        args: dict[str, Any] = {"connect_timeout": int(timeout)}
        if config.dialect == "mssql":
            args = {"timeout": int(timeout)}
        try:
            engine = create_engine(url, connect_args=args, poolclass=NullPool)
        except ModuleNotFoundError as error:
            raise ConnectorError("connector.driver_missing", {"dialect": config.dialect}) from error
    try:
        with engine.connect() as connection:
            if config.dialect == "postgresql":
                connection.execute(text("SET SESSION CHARACTERISTICS AS TRANSACTION READ ONLY"))
            elif config.dialect == "mysql":
                connection.execute(text("SET SESSION TRANSACTION READ ONLY"))
            yield connection
    finally:
        engine.dispose()


def tidy(frame: pd.DataFrame) -> pd.DataFrame:
    """Values a table file cannot hold as they are: exact decimals become floats."""
    for name in frame.columns:
        column = frame[name]
        if column.dtype == object:
            first = column.dropna().head(1).tolist()
            if first and type(first[0]).__name__ == "Decimal":
                frame[name] = pd.to_numeric(column, errors="coerce")
    return frame


def read_chunks(connection: Connection, query: str, chunk_rows: int) -> Iterator[pd.DataFrame]:
    """The result of ``query`` in tables of at most ``chunk_rows`` rows."""
    result = connection.execution_options(stream_results=True).execute(text(query))
    names = list(map(str, result.keys()))
    while True:
        rows = result.fetchmany(chunk_rows)
        if not rows:
            return
        yield tidy(pd.DataFrame([tuple(r) for r in rows], columns=names))


def preview(
    config: DatabaseConfig,
    password: str | None,
    roots: list[Path],
    timeout: float,
    rows: int = 5,
) -> pd.DataFrame:
    """The first rows of the query, which also proves the connection and the query work."""
    check_config(config, roots)
    with open_readonly(config, password, roots, timeout) as connection:
        result = connection.execute(text(check_select(config.query)))
        names = list(map(str, result.keys()))
        return tidy(pd.DataFrame([tuple(r) for r in result.fetchmany(rows)], columns=names))
