"""The ``ingest_csv`` job: turn an uploaded CSV into a Parquet dataset version."""

from pathlib import Path
from typing import Any

from pydantic import BaseModel

from mltp.datasets.encoding import DUCKDB_NATIVE, resolve_encoding, transcode_to_utf8
from mltp.datasets.parquet import Cancelled, CsvInvalid, convert_csv_to_parquet
from mltp.datasets.service import DatasetService
from mltp.jobs.context import JobCancelled, JobContext, JobFailure

# Share of the progress bar given to each stage.
DETECT_END = 0.03
TRANSCODE_END = 0.30


class IngestParams(BaseModel):
    version_id: int


def _remove(*paths: Path | None) -> None:
    for path in paths:
        if path is not None:
            path.unlink(missing_ok=True)


def run_ingest(ctx: JobContext, params: IngestParams) -> dict[str, Any]:
    settings = ctx.settings
    service = DatasetService(ctx.engine)
    version = service.get_version(params.version_id)
    if version is None or not version["raw_path"]:
        raise JobFailure("dataset.version_not_found", str(params.version_id))

    raw = Path(version["raw_path"])
    utf8_copy: Path | None = None
    out = (
        settings.datasets_dir
        / str(version["dataset_id"])
        / f"v{version['version']}"
        / "data.parquet"
    )
    try:
        ctx.log(f"importing {version['original_filename']} ({version['source_bytes']} bytes)")
        ctx.progress(0.01, "detect")
        encoding = resolve_encoding(raw, version["encoding_choice"])
        ctx.log(f"encoding: {encoding}")
        warnings: list[str] = []

        source = raw
        if encoding not in DUCKDB_NATIVE:
            utf8_copy = raw.with_name(raw.name + ".utf8")
            ctx.progress(DETECT_END, "transcode")
            replaced = transcode_to_utf8(
                raw,
                utf8_copy,
                encoding,
                progress=lambda done, total: ctx.progress(
                    DETECT_END + (TRANSCODE_END - DETECT_END) * done / max(total, 1), "transcode"
                ),
            )
            if replaced:
                warnings.append("dataset.encoding_replaced")
                ctx.log(f"{replaced} characters could not be decoded and were replaced")
            source = utf8_copy

        ctx.progress(TRANSCODE_END, "convert")
        result = convert_csv_to_parquet(
            source,
            out,
            memory_limit=settings.duckdb_memory_limit,
            threads=settings.duckdb_threads,
            tmp_dir=settings.tmp_dir,
            should_stop=ctx.cancel_requested,
            # Runs on a helper thread, so it must not raise: report without checking for cancel.
            on_progress=lambda f: ctx.report(TRANSCODE_END + (0.97 - TRANSCODE_END) * f, "convert"),
        )
        if not result.types_inferred:
            warnings.append("dataset.types_not_inferred")
            ctx.log("column types could not be inferred; every column was kept as text")

        service.mark_ready(
            params.version_id,
            parquet_path=str(out),
            rows=result.rows,
            columns=result.columns,
            size_bytes=result.size_bytes,
            encoding=encoding,
            types_inferred=result.types_inferred,
            warnings=warnings,
        )
        ctx.log(f"done: {result.rows} rows, {len(result.columns)} columns")
        # The import is complete and ready at this point. A failure to queue the profile must
        # not turn it into a failure; the page offers to run the profile again.
        try:
            service.attach_profile_job(
                params.version_id, ctx.enqueue("profile_dataset", {"version_id": params.version_id})
            )
        except Exception as error:
            ctx.log(f"could not queue the profile: {error}")
        return {
            "dataset_id": version["dataset_id"],
            "version_id": params.version_id,
            "rows": result.rows,
            "columns": len(result.columns),
        }
    except (Cancelled, JobCancelled):
        service.mark_failed(params.version_id, None, None, status="cancelled")
        _remove(out, out.with_name(out.name + ".part"))
        raise JobCancelled from None
    except CsvInvalid as problem:
        service.mark_failed(params.version_id, problem.code, problem.detail)
        _remove(out, out.with_name(out.name + ".part"))
        raise JobFailure(problem.code, problem.detail) from problem
    except Exception as error:
        service.mark_failed(
            params.version_id, "dataset.ingest_failed", f"{type(error).__name__}: {error}"
        )
        _remove(out, out.with_name(out.name + ".part"))
        raise JobFailure("dataset.ingest_failed", f"{type(error).__name__}: {error}") from error
    finally:
        _remove(raw, utf8_copy)
