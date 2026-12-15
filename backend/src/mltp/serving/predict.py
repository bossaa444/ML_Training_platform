"""Use a trained model on new rows or images: find its file, load it safely, and predict."""

import threading
from collections import OrderedDict
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, cast

import pandas as pd

from mltp.settings import Settings
from mltp.training.bundle import ModelBundle, load_bundle
from mltp.training.errors import ModelIntegrityError, TrainError
from mltp.training.service import TrainingService
from mltp.training.spec import MODEL_FILE
from mltp.training.tables import SUCCEEDED
from mltp.training.train_job import run_dir

if TYPE_CHECKING:
    from mltp.vision.bundle import ImageBundle

IMAGE_TASK = "image_classification"
Kind = Literal["table", "image"]


def kind_of_task(task: str | None) -> Kind:
    return "image" if task == IMAGE_TASK else "table"


class ModelCache:
    """The few models used most recently, so a stream of small requests does not reload one file
    each time. A model is checked against its fingerprint when it is first read."""

    def __init__(self, size: int = 3) -> None:
        self._size = size
        self._items: OrderedDict[tuple[str, str], Any] = OrderedDict()
        self._lock = threading.Lock()

    def get(self, path: Path, sha256: str, loader: Callable[[Path, str], Any] = load_bundle) -> Any:
        key = (str(path), sha256)
        with self._lock:
            if key in self._items:
                self._items.move_to_end(key)
                return self._items[key]
        bundle = loader(path, sha256)  # slow, so outside the lock
        with self._lock:
            self._items[key] = bundle
            while len(self._items) > self._size:
                self._items.popitem(last=False)
        return bundle


def model_file_name(task: str | None) -> str:
    if kind_of_task(task) == "image":
        from mltp.vision.spec import MODEL_FILE as IMAGE_MODEL_FILE

        return IMAGE_MODEL_FILE
    return MODEL_FILE


def model_path(settings: Settings, run_id: int, task: str | None = None) -> Path:
    return run_dir(settings.runs_dir, run_id) / model_file_name(task)


def open_model(
    settings: Settings,
    service: TrainingService,
    run_id: int,
    cache: ModelCache | None = None,
    expect: Kind | None = None,
) -> "ModelBundle | ImageBundle":
    """The model of a finished run, but only if its file is the one that was saved.

    The loader follows the run's task: an image run is read with the image loader, any other with
    the table loader. ``expect`` refuses a run of the other kind (``training.wrong_model_kind``)
    before any file is read.
    """
    run = service.get_internal(run_id)
    if run is None:
        raise TrainError("training.run_not_found", {"id": run_id})
    kind = kind_of_task(run["task"])
    if expect is not None and kind != expect:
        raise TrainError("training.wrong_model_kind", {"id": run_id, "kind": kind})
    if run["status"] != SUCCEEDED or not run["model_sha256"]:
        raise TrainError("training.model_unavailable", {"id": run_id})
    path = model_path(settings, run_id, run["task"])
    loader: Callable[[Path, str], Any] = load_bundle
    if kind == "image":
        from mltp.vision.bundle import load_image_bundle

        loader = load_image_bundle
    try:
        if cache is not None:
            return cache.get(path, run["model_sha256"], loader)  # type: ignore[no-any-return]
        return loader(path, run["model_sha256"])  # type: ignore[no-any-return]
    except ModelIntegrityError as error:
        raise TrainError("training.model_corrupt", {"id": run_id}, str(error)) from error


def open_table_model(
    settings: Settings,
    service: TrainingService,
    run_id: int,
    cache: ModelCache | None = None,
) -> ModelBundle:
    bundle = open_model(settings, service, run_id, cache, expect="table")
    return cast(ModelBundle, bundle)


def open_image_model(
    settings: Settings,
    service: TrainingService,
    run_id: int,
    cache: ModelCache | None = None,
) -> "ImageBundle":
    bundle = open_model(settings, service, run_id, cache, expect="image")
    return bundle  # type: ignore[return-value]


def probability_names(bundle: ModelBundle) -> list[str]:
    return list(bundle.classes or [])


def predict_rows(
    bundle: ModelBundle, frame: pd.DataFrame, probabilities: bool = False
) -> tuple[list[Any], list[list[float]] | None]:
    """A prediction for each row, and the probability of each class if asked and available."""
    labels = bundle.predict(frame)
    if not probabilities:
        return labels, None
    return labels, bundle.predict_proba(frame).round(6).tolist()


def unused_name(wanted: str, taken: set[str]) -> str:
    """``wanted``, or ``wanted_2``, ``wanted_3`` … if the table already has such a column."""
    if wanted not in taken:
        return wanted
    number = 2
    while f"{wanted}_{number}" in taken:
        number += 1
    return f"{wanted}_{number}"
