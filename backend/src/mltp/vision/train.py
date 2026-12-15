"""Train one image classifier, score it and save it. This runs inside the training process.

An ordinary function of an ``ImageSpec`` and two callbacks, so it can be tested without starting
a process. The seed in the spec fixes the split, the model start and the batch order on a CPU;
results on a GPU are not promised to be bit-identical.
"""

import gc
import json
import random
import time
from collections import Counter
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import duckdb
import numpy as np

from mltp.training.errors import TrainError
from mltp.training.evaluate import classification_report, clean
from mltp.training.spec import RESULT_FILE
from mltp.vision.bundle import save_image_bundle
from mltp.vision.catalog import FINAL_LAYER, build_model, image_model_def
from mltp.vision.data import (
    IMAGENET_MEAN,
    IMAGENET_STD,
    ImageFolderDataset,
    build_loader,
    eval_transform,
    train_transform,
)
from mltp.vision.runtime import require_torch
from mltp.vision.spec import MODEL_FILE, ImageSpec
from mltp.vision.split import stratified_split
from mltp.vision.weights import DOWNLOAD_COMMAND, load_pretrained

Report = Callable[[float, str], None]  # fraction, stage
Log = Callable[[str], None]
MAX_TRAINING_FRACTION = 0.98  # evaluating and saving come after the last batch


def should_stop_early(epochs_without_gain: int, patience: int) -> bool:
    """True when ``patience`` is on (> 0) and that many epochs passed without a better score."""
    return patience > 0 and epochs_without_gain >= patience


def is_better(score: float, best: float | None) -> bool:
    return best is None or score > best


def is_cuda_error(error: BaseException) -> bool:
    """Whether ``error`` came from the GPU (driver, kernel, out of memory)."""
    import torch

    if isinstance(error, torch.cuda.OutOfMemoryError):
        return True
    return isinstance(error, RuntimeError) and "CUDA" in str(error)


def read_manifest(path: str) -> list[dict[str, Any]]:
    """Rows ``{path, label}`` of the Manifest, in file order."""
    con = duckdb.connect()
    try:
        rows = con.execute("SELECT path, label FROM read_parquet(?)", [path]).fetchall()
    finally:
        con.close()
    return [{"path": str(p), "label": None if label is None else str(label)} for p, label in rows]


class _Probabilities:
    """The model's test predictions, in the shape ``classification_report`` expects."""

    def __init__(self, proba: np.ndarray) -> None:
        self._proba = proba

    def predict(self, _x: Any) -> np.ndarray:
        return np.asarray(self._proba.argmax(axis=1))

    def predict_proba(self, _x: Any) -> np.ndarray:
        return self._proba


@dataclass
class _Fit:
    history: list[dict[str, Any]] = field(default_factory=list)
    best_state: dict[str, Any] | None = None
    best_epoch: int = 0  # 1-based
    best_train_acc: float = 0.0
    model: Any = None
    device: str = "cpu"


class _Progress:
    """Progress that never goes backwards, even when the run restarts on the CPU."""

    def __init__(self, report: Report) -> None:
        self._report = report
        self._last = 0.0

    def __call__(self, fraction: float, stage: str) -> None:
        self._last = max(self._last, min(fraction, 1.0))
        self._report(self._last, stage)


def _seed_everything(seed: int) -> None:
    import torch

    random.seed(seed)
    np.random.seed(seed)  # noqa: NPY002 - for libraries that use the global generator
    torch.manual_seed(seed)  # also seeds the batch order and, through it, the workers


def frozen_backbone(model: Any, model_id: str, params: dict[str, Any]) -> list[Any]:
    """Layers that ``head_only`` training freezes: every layer but the final one.

    Same condition as in ``build_model``. Empty when the whole network is trained.
    """
    if (
        model_id == "custom_cnn"
        or not params.get("pretrained", True)
        or params.get("mode", "head_only") != "head_only"
    ):
        return []
    final = FINAL_LAYER[model_id]
    return [
        m
        for name, m in model.named_modules()
        if not any(m.children()) and name != final and not name.startswith(final + ".")
    ]


def _run_epoch(
    model: Any,
    loader: Any,
    device: str,
    loss_fn: Any,
    optimizer: Any | None,
    scaler: Any | None,
    on_batch: Callable[[int, int], None] | None,
    frozen: Sequence[Any] = (),
) -> tuple[float, float]:
    """One pass over ``loader``. Trains when ``optimizer`` is given. Returns (loss, accuracy)."""
    import torch

    training = optimizer is not None
    model.train(training)
    for module in frozen:  # a frozen backbone must not update its BatchNorm running statistics
        module.eval()
    use_amp = scaler is not None
    total_loss, correct, seen = 0.0, 0, 0
    batches = len(loader)
    with torch.set_grad_enabled(training):
        for number, (images, targets) in enumerate(loader, start=1):
            images = images.to(device, non_blocking=True)
            targets = targets.to(device, non_blocking=True)
            with torch.autocast(device_type=device, enabled=use_amp):
                outputs = model(images)
                loss = loss_fn(outputs, targets)
            if optimizer is not None:
                optimizer.zero_grad(set_to_none=True)
                if scaler is not None:
                    scaler.scale(loss).backward()
                    scaler.step(optimizer)
                    scaler.update()
                else:
                    loss.backward()
                    optimizer.step()
            count = len(targets)
            total_loss += float(loss.item()) * count
            correct += int((outputs.argmax(dim=1) == targets).sum().item())
            seen += count
            if on_batch is not None:
                on_batch(number, batches)
    return total_loss / max(seen, 1), correct / max(seen, 1)


def _fit(
    spec: ImageSpec,
    device: str,
    sets: dict[str, ImageFolderDataset],
    progress: _Progress,
    log: Log,
    state: _Fit,
) -> None:
    """Train on ``device``. Fills ``state`` as it goes, so the caller sees finished epochs."""
    import torch

    params = spec.params
    epochs = int(params["epochs"])
    patience = int(params.get("patience", 0))
    cuda = device == "cuda"
    state.device = device

    loaders = {
        name: build_loader(
            data, int(params["batch_size"]), name == "train", spec.workers, pin_memory=cuda
        )
        for name, data in sets.items()
        if name != "test" and len(data) > 0
    }
    model = build_model(spec.model_id, len(spec.classes), params)
    if params.get("pretrained") and image_model_def(spec.model_id).pretrained:
        if spec.pretrained_path is None:
            raise TrainError(
                "training.pretrained_missing",
                {"model": spec.model_id, "command": DOWNLOAD_COMMAND},
            )
        # load before training; build_model only set requires_grad, so freezing is unaffected
        load_pretrained(model, Path(spec.pretrained_path))
    model.to(device)
    state.model = model

    frozen = frozen_backbone(model, spec.model_id, params)
    trainable = [p for p in model.parameters() if p.requires_grad]
    optimizer = torch.optim.AdamW(trainable, lr=float(params["learning_rate"]))
    loss_fn = torch.nn.CrossEntropyLoss()
    scaler = torch.amp.GradScaler("cuda") if cuda else None

    best_score: float | None = None
    without_gain = 0
    for epoch in range(1, epochs + 1):
        stage = f"epoch {epoch}/{epochs}"

        def on_batch(number: int, batches: int, epoch: int = epoch, stage: str = stage) -> None:
            fraction = (epoch - 1 + number / batches) / epochs
            progress(min(fraction, MAX_TRAINING_FRACTION), stage)

        train_loss, train_acc = _run_epoch(
            model, loaders["train"], device, loss_fn, optimizer, scaler, on_batch, frozen
        )
        if "val" in loaders:
            val_loss, val_acc = _run_epoch(
                model, loaders["val"], device, loss_fn, None, scaler, None
            )
            score = val_acc
        else:
            val_loss, val_acc, score = None, None, train_acc  # no validation images: use train
        state.history.append(
            {
                "epoch": epoch,
                "train_loss": train_loss,
                "val_loss": val_loss,
                "train_acc": train_acc,
                "val_acc": val_acc,
            }
        )
        val_text = (
            "no validation images"
            if val_loss is None
            else f"val loss {val_loss:.4f} acc {val_acc:.3f}"
        )
        log(f"{stage}: train loss {train_loss:.4f} acc {train_acc:.3f}, {val_text}")

        if is_better(score, best_score):
            best_score, without_gain = score, 0
            state.best_epoch, state.best_train_acc = epoch, train_acc
            state.best_state = {k: v.detach().cpu().clone() for k, v in model.state_dict().items()}
        else:
            without_gain += 1
            if should_stop_early(without_gain, patience):
                log(f"no better score for {patience} epochs: stopping early after epoch {epoch}")
                break


def _predict(model: Any, data: ImageFolderDataset, spec: ImageSpec, device: str) -> np.ndarray:
    """Softmax probabilities, one row per image of ``data``."""
    import torch

    loader = build_loader(
        data, int(spec.params["batch_size"]), False, spec.workers, pin_memory=device == "cuda"
    )
    model.eval()
    parts: list[np.ndarray] = []
    with torch.no_grad():
        for images, _targets in loader:
            logits = model(images.to(device))
            parts.append(torch.softmax(logits.float(), dim=1).cpu().numpy())
    proba = np.concatenate(parts, axis=0).astype(np.float64)
    return np.asarray(proba / proba.sum(axis=1, keepdims=True))  # float32 rows sum to 1 +- 1e-7


def _free_gpu() -> None:
    import torch

    gc.collect()
    if torch.cuda.is_available():
        torch.cuda.empty_cache()


def run_image_training(spec: ImageSpec, report: Report, log: Log) -> dict[str, Any]:
    """Train, score and save. Returns the result that is stored with the run."""
    require_torch()
    import torch
    import torchvision  # type: ignore[import-untyped]

    started = time.monotonic()
    timings: dict[str, float] = {}
    progress = _Progress(report)
    image_model_def(spec.model_id)
    params = spec.params

    progress(0.0, "load")
    class_to_idx = {label: i for i, label in enumerate(spec.classes)}
    rows = [r for r in read_manifest(spec.manifest_path) if r["label"] in class_to_idx]
    labels = [str(r["label"]) for r in rows]
    try:
        split = stratified_split(labels, spec.test_size, spec.validation_split, spec.seed)
    except ValueError as error:
        raise TrainError("training.failed", {}, str(error)) from error
    counts = Counter(labels)
    log(
        f"{len(rows)} images: {len(split.train)} train, {len(split.val)} validation, "
        f"{len(split.test)} test"
    )

    _seed_everything(spec.seed)
    img_size = int(params["img_size"])
    train_tf = train_transform(img_size, bool(params.get("augment", True)))
    plain_tf = eval_transform(img_size)

    def dataset(indices: list[int], transform: Any) -> ImageFolderDataset:
        return ImageFolderDataset(
            [rows[i] for i in indices], spec.images_dir, class_to_idx, transform
        )

    sets = {
        "train": dataset(split.train, train_tf),
        "val": dataset(split.val, plain_tf),
        "test": dataset(split.test, plain_tf),
    }
    timings["load"] = time.monotonic() - started

    device, gpu_fallback = spec.device, False
    if device == "cuda" and not torch.cuda.is_available():
        log("no GPU is available: training on the CPU")
        device, gpu_fallback = "cpu", True

    fit_started = time.monotonic()
    state = _Fit()
    progress(0.01, "epoch 1/" + str(params["epochs"]))
    try:
        _fit(spec, device, sets, progress, log, state)
    except (TrainError, MemoryError):
        raise
    except Exception as error:
        if device == "cuda" and not state.history and is_cuda_error(error):
            log(f"GPU training failed ({type(error).__name__}); starting again on the CPU")
            state = _Fit()
            _free_gpu()
            device, gpu_fallback = "cpu", True
            _seed_everything(spec.seed)
            try:
                _fit(spec, device, sets, progress, log, state)
            except (TrainError, MemoryError):
                raise
            except Exception as again:
                raise TrainError(
                    "training.failed", {}, f"{type(again).__name__}: {again}"
                ) from again
        else:
            raise TrainError("training.failed", {}, f"{type(error).__name__}: {error}") from error
    timings["fit"] = time.monotonic() - fit_started

    assert state.best_state is not None  # noqa: S101 - at least one epoch ran
    state.model.load_state_dict(state.best_state)
    progress(0.99, "evaluate")
    proba = _predict(state.model, sets["test"], spec, device)
    y_test = np.array([class_to_idx[labels[i]] for i in split.test], dtype=int)
    metrics, detail = classification_report(_Probabilities(proba), None, y_test, spec.classes)
    metrics["train_score"] = state.best_train_acc
    detail["history"] = state.history
    timings["evaluate"] = time.monotonic() - fit_started - timings["fit"]

    progress(0.995, "save")
    out = Path(spec.out_dir)
    sha, size = save_image_bundle(
        out / MODEL_FILE,
        arch=spec.model_id,
        classes=list(spec.classes),
        img_size=img_size,
        mean=list(IMAGENET_MEAN),
        std=list(IMAGENET_STD),
        state_dict=state.best_state,
    )
    timings["total"] = time.monotonic() - started

    result = clean(
        {
            "metrics": metrics,
            "report": detail,
            "data": {
                "images_total": len(rows),
                "images_train": len(split.train),
                "images_val": len(split.val),
                "images_test": len(split.test),
                "classes": [{"label": c, "count": counts.get(c, 0)} for c in spec.classes],
                "img_size": img_size,
                "epochs_run": len(state.history),
                "best_epoch": state.best_epoch,
            },
            "model": {
                "id": spec.model_id,
                "params": params,
                "device": device,
                "gpu_fallback": gpu_fallback,
                "file": MODEL_FILE,
                "sha256": sha,
                "bytes": size,
                "versions": {
                    "torch": str(torch.__version__),
                    "torchvision": str(torchvision.__version__),
                },
            },
            "timings": timings,
        }
    )
    (out / RESULT_FILE).write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    progress(1.0, "save")
    return result  # type: ignore[no-any-return]
