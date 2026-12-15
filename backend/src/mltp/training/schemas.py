from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field

Task = Literal["classification", "regression"]
# What a stored run can hold. Requests keep ``Task``: an image run is made from an image dataset,
# never by sending this value.
RunTask = Literal["classification", "regression", "image_classification"]


class JobBrief(BaseModel):
    id: int
    status: str
    progress: float
    stage: str | None


class RunIn(BaseModel):
    dataset_id: int
    version: int | None = None  # default: the newest version that is ready
    target: str = Field(min_length=1, max_length=512)
    model: str = Field(min_length=1, max_length=64)
    task: Task | None = None  # default: guessed from the target column
    features: list[str] | None = Field(default=None, max_length=5000)  # default: every other column
    params: dict[str, Any] | None = None
    test_size: float | None = Field(default=None, ge=0.05, le=0.5)
    seed: int | None = Field(default=None, ge=0, le=2**31 - 1)
    use_gpu: bool = True


class RunCreated(BaseModel):
    run_id: int
    experiment_id: int
    job_id: int
    task: RunTask
    task_guessed: bool


class RunOut(BaseModel):
    id: int
    experiment_id: int
    dataset_id: int
    project_id: int | None = None
    dataset_version: int
    status: str  # queued | running | succeeded | failed | cancelled
    model_id: str
    task: RunTask
    task_guessed: bool
    target: str
    features: list[str]
    params: dict[str, Any]
    test_size: float
    seed: int
    use_gpu: bool
    created_by: str | None = None
    metrics: dict[str, Any] | None
    data_info: dict[str, Any] | None
    model_info: dict[str, Any] | None
    error_code: str | None
    error_params: dict[str, Any]
    error_detail: str | None
    created_at: datetime
    started_at: datetime | None
    finished_at: datetime | None
    job: JobBrief | None


class RunDetail(RunOut):
    report: dict[str, Any] | None


class RunList(BaseModel):
    items: list[RunOut]
    total: int


class ExperimentOut(BaseModel):
    id: int
    name: str
    dataset_id: int
    project_id: int | None = None
    target: str
    created_by: str | None
    created_at: datetime
    run_count: int | None = None


class ExperimentList(BaseModel):
    items: list[ExperimentOut]
    total: int


class RecommendIn(BaseModel):
    rows: int = Field(ge=0)
    has_categorical: bool = False
    goal: Literal["balanced", "accuracy", "speed", "interpretability"] = "balanced"
    skill_level: Literal["beginner", "intermediate", "expert"] = "intermediate"
    task: Task = "classification"


class RecommendOut(BaseModel):
    models: list[str]
    data_size: Literal["small", "medium", "large"]


class SuggestIn(BaseModel):
    dataset_id: int
    version: int | None = None
    target: str = Field(min_length=1, max_length=512)


class SuggestOut(BaseModel):
    task: Task
    reason: str
    distinct: int
    rows: int
    column_type: str


class SystemOut(BaseModel):
    gpus: list[dict[str, Any]]
    gpu_mode: str
    cpu_count: int
    memory_budget_mb: int
    libraries: dict[str, str]
    torch: dict[str, str] | None = None
    torchvision: str | None = None
