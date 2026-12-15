from typing import Any, Literal

from pydantic import BaseModel, Field


class FeatureOut(BaseModel):
    name: str
    role: Literal["numeric", "categorical", "datetime"]


class ModelOut(BaseModel):
    run_id: int
    model_id: str
    task: Literal["classification", "regression", "image_classification"]
    target: str
    features: list[FeatureOut]
    classes: list[str] | None
    bytes: int
    sha256: str
    kind: Literal["table", "image"] = "table"
    img_size: int | None = None  # image models only


class TopOut(BaseModel):
    label: str
    probability: float


class ModelRef(BaseModel):
    run_id: int
    model_id: str


class PredictImageOut(BaseModel):
    top: list[TopOut]
    classes: int
    model: ModelRef


class PredictIn(BaseModel):
    """Rows to score. Each row is an object that maps column names to values."""

    rows: list[dict[str, Any]] = Field(min_length=1)
    probabilities: bool = False


class PredictOut(BaseModel):
    run_id: int
    task: Literal["classification", "regression", "image_classification"]
    classes: list[str] | None
    predictions: list[Any]
    probabilities: list[list[float]] | None = None


class BatchIn(BaseModel):
    dataset_id: int
    version: int | None = None  # default: the newest version that is ready
    format: Literal["csv", "parquet"] = "csv"
    probabilities: bool = False


class BatchCreated(BaseModel):
    job_id: int
    dataset_id: int
    version: int
