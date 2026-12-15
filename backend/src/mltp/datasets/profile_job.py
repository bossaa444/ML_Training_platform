"""The ``profile_dataset`` job: column statistics for one ready dataset version."""

from pathlib import Path
from typing import Any

from pydantic import BaseModel

from mltp.datasets.profile import ProfileCancelled, compute_profile
from mltp.datasets.service import DatasetService
from mltp.jobs.context import JobCancelled, JobContext, JobFailure
from mltp.vision.profile import compute_image_profile


class ProfileParams(BaseModel):
    version_id: int


def _run_image_profile(
    ctx: JobContext, service: DatasetService, version: dict[str, Any]
) -> dict[str, Any]:
    ctx.log(f"profiling images of {version['original_filename']}")
    ctx.progress(0.0, "profile")
    try:
        profile = compute_image_profile(Path(version["parquet_path"]), version["warnings"] or [])
    except Exception as error:
        raise JobFailure("dataset.profile_failed", f"{type(error).__name__}: {error}") from error
    service.set_profile(version["id"], profile)
    ctx.log(f"done: {profile['images']} images, {len(profile['classes'])} classes")
    return {"version_id": version["id"], "images": profile["images"]}


def run_profile(ctx: JobContext, params: ProfileParams) -> dict[str, Any]:
    service = DatasetService(ctx.engine)
    version = service.get_version(params.version_id)
    if version is None or not version["parquet_path"] or not version["columns"]:
        raise JobFailure("dataset.version_not_found", str(params.version_id))

    dataset = service.get_dataset(version["dataset_id"])
    if dataset is not None and dataset["kind"] == "image":
        return _run_image_profile(ctx, service, version)

    ctx.log(f"profiling {version['original_filename']}")
    ctx.progress(0.0, "profile")
    try:
        profile = compute_profile(
            Path(version["parquet_path"]),
            version["columns"],
            memory_limit=ctx.settings.duckdb_memory_limit,
            threads=ctx.settings.duckdb_threads,
            tmp_dir=ctx.settings.tmp_dir,
            should_stop=ctx.cancel_requested,
            on_progress=lambda f: ctx.report(f, "profile"),
            rows_hint=version["rows"],
        )
    except ProfileCancelled:
        raise JobCancelled from None
    except Exception as error:
        raise JobFailure("dataset.profile_failed", f"{type(error).__name__}: {error}") from error

    service.set_profile(params.version_id, profile)
    ctx.log(f"done: {len(profile['columns'])} columns")
    return {"version_id": params.version_id, "columns": len(profile["columns"])}
