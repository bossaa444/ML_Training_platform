"""A trained model together with what is needed to use it on a new table."""

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd

from mltp.training.errors import ModelIntegrityError, TrainError


@dataclass
class ModelBundle:
    """The fitted pipeline, the kind of problem, and the columns it was trained on.

    ``classes`` are the labels of a classifier, in the order its probabilities are given.
    ``features`` lists each input column as ``{"name", "role"}`` (numeric, categorical or
    datetime), which is what a new table has to provide.
    """

    pipeline: Any
    task: str
    target: str
    features: list[dict[str, str]]
    classes: list[str] | None = None

    def check_columns(self, frame: pd.DataFrame) -> None:
        """Refuse a table that lacks a column the model was trained on."""
        missing = [f["name"] for f in self.features if f["name"] not in frame.columns]
        if missing:
            raise TrainError("training.missing_columns", {"columns": missing})

    def _inputs(self, frame: pd.DataFrame) -> pd.DataFrame:
        """The model's columns, in training order, with each one in the type it was trained as.

        Rows that arrive as JSON carry text where a number belongs ("3.5") and numbers where text
        belongs (7). Values that cannot be read as the right type become missing, as they do in
        training, and the model fills them in.
        """
        self.check_columns(frame)
        inputs = frame[[f["name"] for f in self.features]].copy()
        for feature in self.features:
            name, role = feature["name"], feature["role"]
            column = inputs[name]
            if role == "numeric":
                numbers = pd.to_numeric(column, errors="coerce").astype(float)
                inputs[name] = numbers.where(np.isfinite(numbers), np.nan)
            elif role == "datetime":
                inputs[name] = pd.to_datetime(column, errors="coerce")
            else:
                text = column.astype("string")
                inputs[name] = text.astype(object).where(text.notna(), np.nan)
        return inputs

    def predict(self, frame: pd.DataFrame) -> list[Any]:
        """A label (classifier) or a number (regression) for each row."""
        raw = self.pipeline.predict(self._inputs(frame))
        if self.classes is not None:
            return [self.classes[int(i)] for i in raw]
        return [float(v) for v in np.asarray(raw, dtype=float)]

    def predict_proba(self, frame: pd.DataFrame) -> np.ndarray:
        """Probability of each class for each row, columns in the order of ``classes``."""
        if self.classes is None or not hasattr(self.pipeline, "predict_proba"):
            raise TrainError("training.no_probabilities")
        return np.asarray(self.pipeline.predict_proba(self._inputs(frame)))


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            digest.update(chunk)
    return digest.hexdigest()


def save_bundle(bundle: ModelBundle, path: Path) -> tuple[str, int]:
    """Write the model and return ``(sha256, size_in_bytes)`` to store beside the run."""
    path.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(bundle, path, compress=3)
    return file_sha256(path), path.stat().st_size


def load_bundle(path: Path, expected_sha256: str) -> ModelBundle:
    """Read a model back, but only if the file is exactly the one that was saved.

    A model file is a pickle, and loading a pickle runs code. The fingerprint is checked first, so
    a file that was swapped or edited after training is refused before anything in it is read.
    """
    if not path.is_file():
        raise ModelIntegrityError(f"model file is missing: {path.name}")
    if file_sha256(path) != expected_sha256:
        raise ModelIntegrityError(f"model file does not match its fingerprint: {path.name}")
    loaded = joblib.load(path)
    if not isinstance(loaded, ModelBundle):
        raise ModelIntegrityError("model file does not hold a model")
    return loaded
