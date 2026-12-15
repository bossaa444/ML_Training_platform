"""What one image training run is told to do. This is written to disk for the training process."""

from typing import Any, Literal

from pydantic import BaseModel, Field

MODEL_FILE = "model.pt"


class ImageSpec(BaseModel):
    manifest_path: str  # Parquet with the columns ``path`` and ``label``
    images_dir: str  # the ``path`` column is relative to this folder
    classes: list[str] = Field(min_length=2)  # ordered labels; the position is the class number
    model_id: str
    params: dict[str, Any]  # resolved: every parameter of the model has a value
    test_size: float = Field(default=0.2, ge=0.05, le=0.5)
    validation_split: float = Field(default=0.2, ge=0.0, lt=1.0)
    seed: int = Field(default=42, ge=0, le=2**31 - 1)
    device: Literal["cpu", "cuda"] = "cpu"
    workers: int = Field(default=0, ge=0)
    out_dir: str
    pretrained_path: str | None = None
