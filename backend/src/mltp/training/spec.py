"""What one training run is told to do. This is written to disk for the training process."""

from typing import Any, Literal

from pydantic import BaseModel, Field

MODEL_FILE = "model.joblib"
RESULT_FILE = "result.json"
ERROR_FILE = "error.json"


class TrainSpec(BaseModel):
    parquet_path: str
    columns: list[dict[str, str]]  # name and type of every column of the dataset version
    total_rows: int
    target: str
    features: list[str]
    task: Literal["classification", "regression"]
    model_id: str
    params: dict[str, Any]
    test_size: float = Field(default=0.2, ge=0.05, le=0.5)
    seed: int = Field(default=42, ge=0, le=2**31 - 1)
    memory_budget_bytes: int = Field(default=2 * 1024**3, gt=0)
    device: Literal["cpu", "cuda"] = "cpu"
    n_jobs: int = Field(default=1, ge=1)
    out_dir: str
