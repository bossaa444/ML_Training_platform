"""Train one model, score it and save it. This runs inside the training process.

It is an ordinary function of a ``TrainSpec`` and a progress callback, so it can be tested
without starting a process. Everything random takes its seed from the spec: the sample of rows,
the train and test split and the model, so the same spec on the same data gives the same run.
"""

import json
import platform
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
import sklearn
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import LabelEncoder

from mltp.training.bundle import ModelBundle, save_bundle
from mltp.training.catalog import CLASSIFICATION, model_def
from mltp.training.data import Loaded, load_training_frame
from mltp.training.errors import TrainError
from mltp.training.evaluate import (
    classification_report,
    clean,
    feature_importance,
    regression_report,
)
from mltp.training.pipeline import build_pipeline
from mltp.training.spec import MODEL_FILE, RESULT_FILE, TrainSpec

Progress = Callable[[float, str, str | None], None]  # fraction, stage, optional log line
TRAIN_SCORE_ROWS = 20_000


def _library_versions() -> dict[str, str]:
    versions = {"python": platform.python_version(), "scikit-learn": sklearn.__version__}
    for name in ("xgboost", "lightgbm", "catboost"):
        try:
            module = __import__(name)
            versions[name] = str(module.__version__)
        except ImportError:
            continue
    return versions


def _split(
    loaded: Loaded,
    spec: TrainSpec,
    encoded: np.ndarray,
) -> tuple[Any, Any, Any, Any, bool]:
    """Train and test parts, and whether every class is represented in both."""
    classes = spec.task == CLASSIFICATION
    stratify = None
    stratified = False
    if classes:
        counts = np.bincount(encoded)
        test_rows = int(np.ceil(len(encoded) * spec.test_size))
        if counts.min() >= 2 and test_rows >= len(counts):
            stratify = encoded
            stratified = True
    parts = train_test_split(
        loaded.frame, encoded, test_size=spec.test_size, random_state=spec.seed, stratify=stratify
    )
    return (*parts, stratified)


def run_training(spec: TrainSpec, report: Progress) -> dict[str, Any]:
    """Train, score and save. Returns the result that is stored with the run."""
    started = time.monotonic()
    timings: dict[str, float] = {}
    model = model_def(spec.model_id, spec.task)

    report(0.02, "load", "reading the table")
    loaded = load_training_frame(spec)
    timings["load"] = time.monotonic() - started
    info = loaded.info
    if info["sampled"]:
        report(
            0.1,
            "load",
            f"large table: training on {info['rows_used']:,} of {info['rows_usable']:,} rows",
        )
    for gone in loaded.dropped:
        report(0.1, "load", f"column {gone.name!r} is not used ({gone.reason})")

    is_class = spec.task == CLASSIFICATION
    if is_class:
        encoder = LabelEncoder()
        y_all = encoder.fit_transform(loaded.target.to_numpy())
        classes = [str(c) for c in encoder.classes_]
    else:
        y_all = loaded.target.to_numpy(dtype=float)
        classes = None

    report(0.15, "split", None)
    X_train, X_test, y_train, y_test, stratified = _split(loaded, spec, np.asarray(y_all))
    info |= {
        "rows_train": len(X_train),
        "rows_test": len(X_test),
        "stratified_split": stratified if is_class else None,
        "classes": classes,
    }
    if is_class and not stratified:
        report(0.15, "split", "some classes are too small to split evenly; split at random")

    def make(device: str) -> Any:
        estimator = model.build(spec.task, spec.params, spec.seed, spec.n_jobs, device)
        return build_pipeline(
            estimator, loaded.numeric, loaded.categorical, loaded.datetime, model.scaled
        )

    device = spec.device
    gpu_fallback = False
    report(0.2, "fit", f"training {spec.model_id} on {'GPU' if device == 'cuda' else 'CPU'}")
    fit_started = time.monotonic()
    try:
        pipeline = make(device)
        pipeline.fit(X_train, y_train)
    except MemoryError:
        raise
    except Exception as error:
        if device != "cuda":
            raise
        # the GPU could not do it (driver, memory): do the same job on the CPU
        report(0.2, "fit", f"GPU training failed ({type(error).__name__}); retrying on CPU")
        device, gpu_fallback = "cpu", True
        pipeline = make(device)
        pipeline.fit(X_train, y_train)
    timings["fit"] = time.monotonic() - fit_started

    report(0.8, "evaluate", "scoring on the test rows")
    if is_class:
        metrics, detail = classification_report(pipeline, X_test, y_test, classes or [])
    else:
        metrics, detail = regression_report(pipeline, X_test, y_test, spec.seed)
    train_rows = min(len(X_train), TRAIN_SCORE_ROWS)
    metrics["train_score"] = float(
        pipeline.score(X_train.iloc[:train_rows], np.asarray(y_train)[:train_rows])
    )
    detail["importance"] = feature_importance(pipeline, X_test, y_test, spec.task, spec.seed)
    timings["evaluate"] = time.monotonic() - fit_started - timings["fit"]

    report(0.95, "save", "saving the model")
    bundle = ModelBundle(
        pipeline=pipeline,
        task=spec.task,
        target=spec.target,
        features=[
            {"name": n, "role": r}
            for r, names in (
                ("numeric", loaded.numeric),
                ("categorical", loaded.categorical),
                ("datetime", loaded.datetime),
            )
            for n in names
        ],
        classes=classes,
    )
    out = Path(spec.out_dir)
    sha, size = save_bundle(bundle, out / MODEL_FILE)
    timings["total"] = time.monotonic() - started

    result = clean(
        {
            "metrics": metrics,
            "report": detail,
            "data": {
                **info,
                "features_used": [f["name"] for f in bundle.features],
                "features_dropped": [{"name": d.name, "reason": d.reason} for d in loaded.dropped],
            },
            "model": {
                "id": spec.model_id,
                "params": spec.params,
                "device": device,
                "gpu_fallback": gpu_fallback,
                "file": MODEL_FILE,
                "sha256": sha,
                "bytes": size,
            },
            "timings": timings,
            "versions": _library_versions(),
        }
    )
    (out / RESULT_FILE).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    report(1.0, "save", None)
    return result  # type: ignore[no-any-return]


def check_spec_columns(spec: TrainSpec) -> None:
    """Fail early, with a clear message, if the target or a feature is not in the table."""
    names = {c["name"] for c in spec.columns}
    if spec.target not in names:
        raise TrainError("training.unknown_column", {"column": spec.target})
    for feature in spec.features:
        if feature not in names:
            raise TrainError("training.unknown_column", {"column": feature})
