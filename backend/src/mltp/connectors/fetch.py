"""Bring the data of a connector into a Parquet file, in pieces so RAM stays small."""

import shutil
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from mltp.connectors import rest, sql
from mltp.connectors.errors import ConnectorError
from mltp.connectors.files import TABLE_SUFFIXES, resolve_inside
from mltp.connectors.schemas import DatabaseSecret, FilesConfig, RestSecret
from mltp.datasets.encoding import DUCKDB_NATIVE, resolve_encoding, transcode_to_utf8
from mltp.datasets.parquet import (
    Cancelled,
    convert_csv_to_parquet,
    copy_to_parquet,
    describe_parquet,
)
from mltp.datasets.query import literal
from mltp.settings import Settings

Progress = Callable[[int], None]


def preview_frame(
    kind: str, config: dict[str, Any], secret: dict[str, Any], settings: Settings
) -> pd.DataFrame:
    """The first few rows a connector gives, which proves it can connect and read."""
    timeout = settings.connector_timeout_seconds
    roots = settings.files_roots
    if kind == "database":
        db = sql.DatabaseConfig.model_validate(config)
        password = DatabaseSecret.model_validate(secret).password
        return sql.preview(db, password, roots, timeout)
    if kind == "rest_api":
        api = rest.RestConfig.model_validate(config)
        keys = RestSecret.model_validate(secret)
        return rest.preview(api, keys.headers, keys.params, timeout)
    return _file_preview(FilesConfig.model_validate(config), settings)


def _file_preview(config: FilesConfig, settings: Settings) -> pd.DataFrame:
    path = resolve_inside(settings.files_roots, config.root, config.path, TABLE_SUFFIXES)
    suffix = path.suffix.lower()
    if suffix == ".xlsx":
        return pd.read_excel(path, sheet_name=config.sheet or 0, nrows=5)
    reader = _duckdb_reader(path, suffix)
    con = duckdb.connect(":memory:")
    try:
        return con.execute(f"SELECT * FROM {reader} LIMIT 5").df()  # noqa: S608
    except duckdb.Error as error:
        raise ConnectorError("connector.file_unreadable") from error
    finally:
        con.close()


def _duckdb_reader(path: Path, suffix: str) -> str:
    quoted = literal(path)
    if suffix == ".parquet":
        return f"read_parquet({quoted})"
    if suffix in (".json", ".jsonl", ".ndjson"):
        return f"read_json_auto({quoted})"
    return f"read_csv({quoted}, header=true, auto_detect=true)"


def fetch_to_parquet(
    kind: str,
    config: dict[str, Any],
    secret: dict[str, Any],
    settings: Settings,
    out: Path,
    work: Path,
    *,
    should_stop: Callable[[], bool],
    on_rows: Progress,
) -> tuple[int, list[dict[str, str]]]:
    """Write ``out`` and return its row count and columns. ``work`` is scratch space."""
    out.parent.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    if kind == "server_files":
        _fetch_file(FilesConfig.model_validate(config), settings, out, work, should_stop)
    else:
        chunks = _chunks(kind, config, secret, settings)
        _write_chunks(chunks, out, work, should_stop, on_rows)
    rows, columns = describe_parquet(out)
    if rows == 0:
        out.unlink(missing_ok=True)
        raise ConnectorError("connector.no_rows")
    return rows, columns


def _chunks(
    kind: str, config: dict[str, Any], secret: dict[str, Any], settings: Settings
) -> Iterator[pd.DataFrame]:
    size = settings.connector_chunk_rows
    timeout = settings.connector_timeout_seconds
    if kind == "database":
        db = sql.DatabaseConfig.model_validate(config)
        password = DatabaseSecret.model_validate(secret).password
        sql.check_config(db, settings.files_roots)
        with sql.open_readonly(db, password, settings.files_roots, timeout) as connection:
            yield from sql.read_chunks(connection, sql.check_select(db.query), size)
    else:
        api = rest.RestConfig.model_validate(config)
        keys = RestSecret.model_validate(secret)
        yield from rest.iter_chunks(api, keys.headers, keys.params, timeout, size)


def _write_chunks(
    chunks: Iterator[pd.DataFrame],
    out: Path,
    work: Path,
    should_stop: Callable[[], bool],
    on_rows: Progress,
) -> None:
    writer = duckdb.connect(":memory:")
    parts: list[Path] = []
    rows = 0
    try:
        for frame in chunks:
            if should_stop():
                raise Cancelled
            part = work / f"part-{len(parts):06d}.parquet"
            writer.register("chunk", frame)
            try:
                writer.execute(f"COPY chunk TO {literal(part)} (FORMAT parquet, COMPRESSION zstd)")
            finally:
                writer.unregister("chunk")
            parts.append(part)
            rows += len(frame)
            on_rows(rows)
        if not parts:
            raise ConnectorError("connector.no_rows")
        files = "[" + ", ".join(literal(p) for p in parts) + "]"
        partial = out.with_name(out.name + ".part")
        writer.execute(
            f"COPY (SELECT * FROM read_parquet({files}, union_by_name=true)) "  # noqa: S608
            f"TO {literal(partial)} (FORMAT parquet, COMPRESSION zstd)"
        )
        partial.replace(out)
    finally:
        writer.close()
        shutil.rmtree(work, ignore_errors=True)


def _fetch_file(
    config: FilesConfig,
    settings: Settings,
    out: Path,
    work: Path,
    should_stop: Callable[[], bool],
) -> None:
    path = resolve_inside(settings.files_roots, config.root, config.path, TABLE_SUFFIXES)
    suffix = path.suffix.lower()
    try:
        if suffix in (".csv", ".tsv", ".txt"):
            _fetch_csv(path, settings, out, work, should_stop)
        elif suffix == ".xlsx":
            frame = pd.read_excel(path, sheet_name=config.sheet or 0)
            _write_chunks(iter([frame]), out, work, should_stop, lambda _rows: None)
        else:
            partial = out.with_name(out.name + ".part")
            copy_to_parquet(
                f"SELECT * FROM {_duckdb_reader(path, suffix)}",  # noqa: S608
                [],
                partial,
                memory_limit=settings.duckdb_memory_limit,
                threads=settings.duckdb_threads,
                tmp_dir=settings.tmp_dir,
                should_stop=should_stop,
                on_progress=None,
            )
            partial.replace(out)
    except (duckdb.Error, ValueError, KeyError) as error:
        raise ConnectorError("connector.file_unreadable") from error


def _fetch_csv(
    path: Path,
    settings: Settings,
    out: Path,
    work: Path,
    should_stop: Callable[[], bool],
) -> None:
    source = path
    encoding = resolve_encoding(path, "auto")
    if encoding not in DUCKDB_NATIVE:
        source = work / "utf8.csv"
        transcode_to_utf8(path, source, encoding)
    convert_csv_to_parquet(
        source,
        out,
        memory_limit=settings.duckdb_memory_limit,
        threads=settings.duckdb_threads,
        tmp_dir=settings.tmp_dir,
        should_stop=should_stop,
    )
