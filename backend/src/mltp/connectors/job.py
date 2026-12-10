"""The ``fetch_connector`` job: pull the data of a connector into a new dataset version."""

import shutil
from typing import Any

from pydantic import BaseModel

from mltp.connectors.crypto import SecretError, load_box, redact
from mltp.connectors.errors import ConnectorError
from mltp.connectors.fetch import fetch_to_parquet
from mltp.connectors.service import ConnectorService
from mltp.datasets.parquet import Cancelled, CsvInvalid
from mltp.datasets.service import DatasetService
from mltp.jobs.context import JobCancelled, JobContext, JobFailure

DETAIL_LIMIT = 600


class FetchParams(BaseModel):
    connector_id: int
    version_id: int


def run_fetch(ctx: JobContext, params: FetchParams) -> dict[str, Any]:
    settings = ctx.settings
    datasets = DatasetService(ctx.engine)
    version = datasets.get_version(params.version_id)
    if version is None:
        raise JobFailure("dataset.version_not_found", str(params.version_id))
    out = (
        settings.datasets_dir
        / str(version["dataset_id"])
        / f"v{version['version']}"
        / "data.parquet"
    )
    work = settings.tmp_dir / f"fetch-{ctx.job_id}"
    secret: dict[str, Any] = {}

    def fail(code: str, detail: str | None) -> JobFailure:
        # whatever the message says, no secret value is allowed to stay in it
        clean = redact(detail, secret)[:DETAIL_LIMIT] if detail else None
        datasets.mark_failed(params.version_id, code, clean)
        out.unlink(missing_ok=True)
        return JobFailure(code, clean)

    try:
        found = ConnectorService(ctx.engine, load_box(settings)).get_internal(params.connector_id)
        if found is None:
            raise fail("connector.not_found", str(params.connector_id))
        record, secret = found
        # no URL, host or query goes into the log: they can hold a token
        ctx.log(f"fetching from connector {record['id']} ({record['kind']})")
        ctx.progress(0.02, "fetch")

        def on_rows(rows: int) -> None:
            ctx.log(f"{rows:,} rows read")
            ctx.progress(min(0.9, 0.05 + 0.85 * rows / (rows + 500_000)), "fetch")

        rows, columns = fetch_to_parquet(
            record["kind"],
            record["config"],
            secret,
            settings,
            out,
            work,
            should_stop=ctx.cancel_requested,
            on_rows=on_rows,
        )
        ctx.progress(0.95, "convert")
        datasets.mark_ready(
            params.version_id,
            parquet_path=str(out),
            rows=rows,
            columns=columns,
            size_bytes=out.stat().st_size,
            encoding="utf-8",
            types_inferred=True,
            warnings=[],
        )
        ConnectorService(ctx.engine, load_box(settings)).mark_fetched(params.connector_id)
        ctx.log(f"done: {rows:,} rows, {len(columns)} columns")
        try:
            datasets.attach_profile_job(
                params.version_id, ctx.enqueue("profile_dataset", {"version_id": params.version_id})
            )
        except Exception as error:
            ctx.log(f"could not queue the profile: {redact(str(error), secret)}")
        return {
            "dataset_id": version["dataset_id"],
            "version_id": params.version_id,
            "rows": rows,
            "columns": len(columns),
        }
    except JobFailure:
        raise
    except (Cancelled, JobCancelled):
        datasets.mark_failed(params.version_id, None, None, status="cancelled")
        out.unlink(missing_ok=True)
        raise JobCancelled from None
    except ConnectorError as error:
        raise fail(error.code, error.detail) from error
    except SecretError as error:
        raise fail(error.code, None) from error
    except CsvInvalid as problem:
        raise fail(problem.code, problem.detail) from problem
    except Exception as error:
        raise fail("connector.fetch_failed", f"{type(error).__name__}: {error}") from error
    finally:
        shutil.rmtree(work, ignore_errors=True)
