import os
from importlib import metadata
from pathlib import Path
from typing import Annotated, Any, cast

import duckdb
from fastapi import APIRouter, Depends, Query, Request

from mltp.access.guard import Guarded
from mltp.access.policy import Action
from mltp.access.principal import CurrentPrincipal
from mltp.auth.deps import CurrentUser
from mltp.core.errors import ApiError
from mltp.datasets.profile import kind_of
from mltp.datasets.query import connect, literal, quote
from mltp.datasets.service import DatasetService
from mltp.jobs.router import get_job_service
from mltp.jobs.service import JobService
from mltp.settings import Settings
from mltp.training.catalog import (
    CATALOG,
    CLASSIFICATION,
    describe_catalog,
    load_overrides,
    load_run_defaults,
    model_def,
    resolve_params,
)
from mltp.training.errors import TrainError
from mltp.training.gpu import detect_gpus
from mltp.training.recommend import data_size_label, get_model_recommendation, guess_task
from mltp.training.schemas import (
    ExperimentList,
    ExperimentOut,
    RecommendIn,
    RecommendOut,
    RunCreated,
    RunDetail,
    RunIn,
    RunList,
    SuggestIn,
    SuggestOut,
    SystemOut,
)
from mltp.training.service import SORTABLE_METRICS, TrainingService
from mltp.vision.runtime import torch_info

router = APIRouter(prefix="/api", tags=["training"])


def get_training_service(request: Request) -> TrainingService:
    return cast(TrainingService, request.app.state.training_service)


def get_datasets(request: Request) -> DatasetService:
    return cast(DatasetService, request.app.state.dataset_service)


def get_app_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


Training = Annotated[TrainingService, Depends(get_training_service)]
Datasets = Annotated[DatasetService, Depends(get_datasets)]
Jobs = Annotated[JobService, Depends(get_job_service)]
Config = Annotated[Settings, Depends(get_app_settings)]


def _refuse(error: TrainError) -> ApiError:
    return ApiError(422, error.code, error.params)


def _ready_version(
    datasets: DatasetService, dataset_id: int, version: int | None
) -> dict[str, Any]:
    """The version to train on: the one asked for, or the newest that is ready."""
    detail = datasets.get_dataset(dataset_id)
    if detail is None:
        raise ApiError(404, "dataset.not_found", {"id": dataset_id})
    ready = [v for v in detail["versions"] if v["status"] == "ready"]
    chosen = next((v for v in ready if version in (None, v["version"])), None)
    if chosen is None:
        if version is not None and any(v["version"] == version for v in detail["versions"]):
            raise ApiError(409, "dataset.not_ready", {"id": dataset_id, "version": version})
        code = "dataset.version_not_found" if version is not None else "dataset.not_ready"
        raise ApiError(404 if version is not None else 409, code, {"id": dataset_id})
    record = datasets.find_version(dataset_id, chosen["version"])
    assert record is not None  # noqa: S101 - it was just listed
    return record


def _target_summary(version: dict[str, Any], column: str, tmp_dir: Path) -> tuple[str, int, int]:
    """``(type, distinct values, rows)`` of a column, counted from the Parquet file."""
    types = {c["name"]: c["type"] for c in version["columns"]}
    if column not in types:
        raise ApiError(422, "training.unknown_column", {"column": column})
    con = connect("512MB", 2, tmp_dir)
    try:
        row = con.execute(
            f"SELECT count(DISTINCT {quote(column)}), count({quote(column)}) "  # noqa: S608
            f"FROM read_parquet({literal(Path(version['parquet_path']))})"
        ).fetchone()
    except duckdb.Error as error:
        raise ApiError(422, "training.unknown_column", {"column": column}) from error
    finally:
        con.close()
    return types[column], int(row[0]) if row else 0, int(row[1]) if row else 0


@router.get("/training/models")
def list_models(
    settings: Config,
    task: Annotated[
        str | None, Query(pattern="^(classification|regression|image_classification)$")
    ] = None,
) -> list[dict[str, Any]]:
    """Every model that can be trained, with its parameters and their defaults."""
    if task == "image_classification":
        from mltp.vision.catalog import describe_image_catalog, load_image_overrides

        return describe_image_catalog(load_image_overrides(settings.models_config))
    return describe_catalog(task, load_overrides(settings.models_config))


def _version_of(package: str) -> str | None:
    try:
        return metadata.version(package)
    except metadata.PackageNotFoundError:
        return None


@router.get("/training/system", response_model=SystemOut)
def training_system(settings: Config) -> SystemOut:
    libraries = {}
    for name in ("scikit-learn", "xgboost", "lightgbm", "catboost"):
        try:
            libraries[name] = metadata.version(name)
        except metadata.PackageNotFoundError:
            continue
    return SystemOut(
        gpus=list(detect_gpus()),
        gpu_mode=settings.gpu,
        cpu_count=os.cpu_count() or 1,
        memory_budget_mb=settings.train_memory_budget_mb,
        libraries=libraries,
        torch=torch_info(),
        torchvision=_version_of("torchvision"),
    )


@router.post("/training/recommend", response_model=RecommendOut)
def recommend(body: RecommendIn) -> RecommendOut:
    return RecommendOut(
        models=get_model_recommendation(
            body.rows, body.has_categorical, body.goal, body.skill_level, body.task
        ),
        data_size=data_size_label(body.rows),
    )


@router.post("/training/suggest-task", response_model=SuggestOut)
def suggest_task(
    body: SuggestIn, datasets: Datasets, settings: Config, guard: Guarded
) -> SuggestOut:
    """Whether a column looks like classes or a quantity, so the form can start with a guess."""
    guard.dataset(body.dataset_id, Action.READ)
    version = _ready_version(datasets, body.dataset_id, body.version)
    type_name, distinct, rows = _target_summary(version, body.target, settings.tmp_dir)
    task, reason = guess_task(kind_of(type_name), type_name, distinct, rows)
    return SuggestOut(task=task, reason=reason, distinct=distinct, rows=rows, column_type=type_name)  # type: ignore[arg-type]


def _create_image_run(
    body: RunIn,
    version: dict[str, Any],
    training: TrainingService,
    datasets: DatasetService,
    jobs: JobService,
    settings: Settings,
    who: str | None,
) -> RunCreated:
    """Queue the training of an image model. The target is always the Manifest's ``label``."""
    from mltp.vision import runtime
    from mltp.vision.catalog import (
        IMAGE_CATALOG,
        load_image_defaults,
        load_image_overrides,
        resolve_image_params,
    )
    from mltp.vision.train_job import read_classes
    from mltp.vision.weights import DOWNLOAD_COMMAND, weights_path

    if body.model not in IMAGE_CATALOG:
        raise ApiError(
            409, "training.model_not_for_dataset", {"model": body.model, "kind": "image"}
        )
    try:
        classes = read_classes(version["parquet_path"])
    except duckdb.Error as error:
        raise ApiError(422, "training.dataset_unlabeled", {"id": body.dataset_id}) from error
    if len(classes) < 2:
        raise ApiError(422, "training.dataset_unlabeled", {"id": body.dataset_id})
    try:
        params = resolve_image_params(
            body.model, body.params, load_image_overrides(settings.models_config)
        )
        runtime.require_torch()
    except TrainError as error:
        raise _refuse(error) from error
    wants_weights = params.get("pretrained") and IMAGE_CATALOG[body.model].pretrained
    if wants_weights and not weights_path(settings, body.model).is_file():
        raise ApiError(
            422,
            "training.pretrained_missing",
            {"model": body.model, "command": DOWNLOAD_COMMAND},
        )

    defaults = load_image_defaults(settings.models_config)
    dataset = datasets.get_dataset(body.dataset_id)
    name = f"{dataset['name'] if dataset else body.dataset_id} · label"
    experiment_id = training.experiment_for(body.dataset_id, "label", name, created_by=who)
    run_id = training.create_run(
        experiment_id=experiment_id,
        dataset_version=version["version"],
        model_id=body.model,
        task="image_classification",
        task_guessed=False,
        target="label",
        features=[],
        params=params,
        test_size=body.test_size if body.test_size is not None else defaults["test_size"],
        seed=body.seed if body.seed is not None else defaults["seed"],
        use_gpu=body.use_gpu,
        created_by=who,
    )
    try:
        job_id = jobs.enqueue(
            "train_image",
            {"run_id": run_id},
            created_by=who,
            project_id=jobs.project_of_dataset(body.dataset_id),
        )
    except Exception:
        training.mark_failed(run_id, "training.failed", {}, "could not queue the job")
        raise
    training.attach_job(run_id, job_id)
    return RunCreated(
        run_id=run_id,
        experiment_id=experiment_id,
        job_id=job_id,
        task="image_classification",
        task_guessed=False,
    )


@router.post("/runs", response_model=RunCreated, status_code=202)
def create_run(
    body: RunIn,
    training: Training,
    datasets: Datasets,
    jobs: Jobs,
    settings: Config,
    who: CurrentUser,
    guard: Guarded,
) -> RunCreated:
    """Queue the training of one model. Runs on the same dataset and target form one experiment."""
    guard.dataset(body.dataset_id, Action.EDIT)
    version = _ready_version(datasets, body.dataset_id, body.version)
    record = datasets.get_dataset(body.dataset_id)
    is_image = record is not None and record.get("kind") == "image"
    if is_image:
        return _create_image_run(body, version, training, datasets, jobs, settings, who)
    from mltp.vision.catalog import IMAGE_CATALOG

    if body.model in IMAGE_CATALOG:
        raise ApiError(
            409, "training.model_not_for_dataset", {"model": body.model, "kind": "table"}
        )
    names = [c["name"] for c in version["columns"]]
    if body.target not in names:
        raise ApiError(422, "training.unknown_column", {"column": body.target})
    features = (
        body.features if body.features is not None else [n for n in names if n != body.target]
    )
    unknown = [f for f in features if f not in names]
    if unknown:
        raise ApiError(422, "training.unknown_column", {"column": unknown[0]})
    features = [f for f in dict.fromkeys(features) if f != body.target]
    if not features:
        raise ApiError(422, "training.no_features", {})

    task, guessed = body.task, body.task is None
    if task is None:
        type_name, distinct, rows = _target_summary(version, body.target, settings.tmp_dir)
        task = guess_task(kind_of(type_name), type_name, distinct, rows)[0]  # type: ignore[assignment]
    try:
        params = resolve_params(
            body.model, task or CLASSIFICATION, body.params, load_overrides(settings.models_config)
        )
    except TrainError as error:
        raise _refuse(error) from error

    defaults = load_run_defaults(settings.models_config)
    dataset = datasets.get_dataset(body.dataset_id)
    name = f"{dataset['name'] if dataset else body.dataset_id} · {body.target}"
    experiment_id = training.experiment_for(body.dataset_id, body.target, name, created_by=who)
    run_id = training.create_run(
        experiment_id=experiment_id,
        dataset_version=version["version"],
        model_id=body.model,
        task=task or CLASSIFICATION,
        task_guessed=guessed,
        target=body.target,
        features=features,
        params=params,
        test_size=body.test_size if body.test_size is not None else defaults["test_size"],
        seed=body.seed if body.seed is not None else defaults["seed"],
        use_gpu=body.use_gpu,
        created_by=who,
    )
    try:
        job_id = jobs.enqueue(
            "train_model",
            {"run_id": run_id},
            created_by=who,
            project_id=jobs.project_of_dataset(body.dataset_id),
        )
    except Exception:
        training.mark_failed(run_id, "training.failed", {}, "could not queue the job")
        raise
    training.attach_job(run_id, job_id)
    return RunCreated(
        run_id=run_id,
        experiment_id=experiment_id,
        job_id=job_id,
        task=task or CLASSIFICATION,  # type: ignore[arg-type]
        task_guessed=guessed,
    )


@router.get("/runs", response_model=RunList)
def list_runs(
    training: Training,
    principal: CurrentPrincipal,
    experiment_id: int | None = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    status: Annotated[
        str | None, Query(pattern="^(queued|running|succeeded|failed|cancelled)$")
    ] = None,
    model: Annotated[str | None, Query(max_length=64)] = None,
    sort: Annotated[str, Query(max_length=32)] = "created",
    desc: bool = True,
    project_id: Annotated[int | None, Query()] = None,
) -> RunList:
    if sort not in SORTABLE_METRICS | {"created", "model"}:
        raise ApiError(422, "training.invalid_sort", {"sort": sort})
    items, total = training.list_runs(
        experiment_id,
        limit,
        offset,
        status=status,
        model_id=model,
        sort=sort,
        descending=desc,
        project_ids=principal.visible(project_id),
    )
    return RunList.model_validate({"items": items, "total": total})


@router.get("/runs/{run_id}", response_model=RunDetail)
def get_run(run_id: int, training: Training, guard: Guarded) -> RunDetail:
    guard.run(run_id, Action.READ)
    record = training.get_run(run_id)
    if record is None:
        raise ApiError(404, "training.run_not_found", {"id": run_id})
    return RunDetail.model_validate(record)


@router.get("/experiments", response_model=ExperimentList)
def list_experiments(
    training: Training,
    principal: CurrentPrincipal,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
    project_id: Annotated[int | None, Query()] = None,
) -> ExperimentList:
    items, total = training.list_experiments(limit, offset, principal.visible(project_id))
    return ExperimentList.model_validate({"items": items, "total": total})


@router.get("/experiments/{experiment_id}", response_model=ExperimentOut)
def get_experiment(experiment_id: int, training: Training, guard: Guarded) -> ExperimentOut:
    guard.experiment(experiment_id, Action.READ)
    record = training.get_experiment(experiment_id)
    if record is None:
        raise ApiError(404, "training.experiment_not_found", {"id": experiment_id})
    return ExperimentOut.model_validate(record)


__all__ = ["CATALOG", "model_def", "router"]
