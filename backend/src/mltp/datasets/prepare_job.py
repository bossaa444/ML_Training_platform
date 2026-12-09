"""The ``apply_recipe`` job: run a recipe over a version and keep the result as a new one."""

from pathlib import Path
from typing import Any

from pydantic import BaseModel

from mltp.datasets.parquet import Cancelled, copy_to_parquet, describe_parquet
from mltp.datasets.recipe import Recipe, compile_recipe
from mltp.datasets.service import DatasetService
from mltp.jobs.context import JobCancelled, JobContext, JobFailure


class ApplyParams(BaseModel):
    version_id: int  # the new version, which already records its source and recipe


def run_apply(ctx: JobContext, params: ApplyParams) -> dict[str, Any]:
    settings = ctx.settings
    service = DatasetService(ctx.engine)
    target = service.get_version(params.version_id)
    if target is None or target["recipe"] is None or target["source_version"] is None:
        raise JobFailure("dataset.version_not_found", str(params.version_id))
    source = service.find_version(target["dataset_id"], target["source_version"])
    if source is None or not source["parquet_path"] or not source["columns"]:
        raise JobFailure("dataset.version_not_found", f"source of {params.version_id}")

    out = (
        settings.datasets_dir / str(target["dataset_id"]) / f"v{target['version']}" / "data.parquet"
    )
    part = out.with_name(out.name + ".part")
    try:
        recipe = Recipe.model_validate(target["recipe"])
        compiled = compile_recipe(recipe, Path(source["parquet_path"]), source["columns"])
        if compiled.failed_at is not None:
            raise JobFailure("recipe.invalid", f"step {compiled.failed_at + 1}: {compiled.reason}")
        ctx.log(f"applying {len(recipe.steps)} steps to v{source['version']}")
        ctx.progress(0.02, "apply")
        out.parent.mkdir(parents=True, exist_ok=True)
        copy_to_parquet(
            compiled.sql,
            compiled.params,
            part,
            memory_limit=settings.duckdb_memory_limit,
            threads=settings.duckdb_threads,
            tmp_dir=settings.tmp_dir,
            should_stop=ctx.cancel_requested,
            on_progress=lambda f: ctx.report(0.02 + 0.96 * f, "apply"),
        )
        part.replace(out)
        rows, columns = describe_parquet(out)
        if rows == 0:
            raise JobFailure("dataset.no_rows", "the recipe removed every row")
        service.mark_ready(
            params.version_id,
            parquet_path=str(out),
            rows=rows,
            columns=columns,
            size_bytes=out.stat().st_size,
            encoding=source["encoding"] or "utf-8",
            types_inferred=True,
            warnings=[],
        )
        ctx.log(f"done: {rows} rows, {len(columns)} columns")
        try:
            service.attach_profile_job(
                params.version_id, ctx.enqueue("profile_dataset", {"version_id": params.version_id})
            )
        except Exception as error:
            ctx.log(f"could not queue the profile: {error}")
        return {"version_id": params.version_id, "rows": rows, "columns": len(columns)}
    except (Cancelled, JobCancelled):
        service.mark_failed(params.version_id, None, None, status="cancelled")
        _cleanup(out, part)
        raise JobCancelled from None
    except JobFailure as failure:
        service.mark_failed(params.version_id, failure.code, failure.detail)
        _cleanup(out, part)
        raise
    except Exception as error:
        detail = f"{type(error).__name__}: {error}"
        service.mark_failed(params.version_id, "dataset.apply_failed", detail)
        _cleanup(out, part)
        raise JobFailure("dataset.apply_failed", detail) from error


def _cleanup(*paths: Path) -> None:
    for path in paths:
        path.unlink(missing_ok=True)
