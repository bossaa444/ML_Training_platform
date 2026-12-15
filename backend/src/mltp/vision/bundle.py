"""A trained image model on disk: a plain dict of numbers and tensors, never a pickled object.

The file is read with ``torch.load(weights_only=True)`` only after its SHA-256 matches the value
stored when it was saved, so a file edited or swapped after training is refused before torch
opens it.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import torch

from mltp.training.bundle import file_sha256
from mltp.training.errors import ModelIntegrityError, TrainError
from mltp.vision.catalog import IMAGE_CATALOG, build_model

FORMAT = 1


@dataclass
class ImageBundle:
    arch: str
    classes: list[str]
    img_size: int
    mean: list[float]
    std: list[float]
    model: torch.nn.Module  # in eval mode, on the CPU


def save_image_bundle(
    path: Path,
    *,
    arch: str,
    classes: list[str],
    img_size: int,
    mean: list[float],
    std: list[float],
    state_dict: dict[str, torch.Tensor],
) -> tuple[str, int]:
    """Write the model and return ``(sha256, size_in_bytes)`` to store beside the run."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "format": FORMAT,
        "arch": arch,
        "classes": [str(c) for c in classes],
        "img_size": int(img_size),
        "mean": [float(v) for v in mean],
        "std": [float(v) for v in std],
        "num_classes": len(classes),
        "state_dict": {k: v.detach().cpu().contiguous() for k, v in state_dict.items()},
    }
    torch.save(payload, path)
    return file_sha256(path), path.stat().st_size


def _bad(reason: str) -> ModelIntegrityError:
    return ModelIntegrityError(f"model file is not a valid image model: {reason}")


def _floats(value: Any, name: str) -> list[float]:
    ok = isinstance(value, list) and all(
        isinstance(v, (int, float)) and not isinstance(v, bool) for v in value
    )
    if not ok:
        raise _bad(name)
    return [float(v) for v in value]


def load_image_bundle(path: Path, expected_sha256: str) -> ImageBundle:
    """Read a model back, but only if the file is exactly the one that was saved."""
    if not path.is_file():
        raise ModelIntegrityError(f"model file is missing: {path.name}")
    if file_sha256(path) != expected_sha256:
        raise ModelIntegrityError(f"model file does not match its fingerprint: {path.name}")
    try:
        data = torch.load(path, map_location="cpu", weights_only=True)
    except Exception as error:
        raise _bad("it cannot be read") from error
    if not isinstance(data, dict):
        raise _bad("not a dict")
    try:
        arch, classes = data["arch"], data["classes"]
        img_size, num_classes = data["img_size"], data["num_classes"]
        state, version = data["state_dict"], data["format"]
        mean, std = _floats(data["mean"], "mean"), _floats(data["std"], "std")
    except KeyError as error:
        raise _bad(f"missing {error}") from error
    if version != FORMAT:
        raise _bad("format")
    if not isinstance(arch, str) or arch not in IMAGE_CATALOG:
        raise _bad("arch")
    if not isinstance(classes, list) or not all(isinstance(c, str) for c in classes):
        raise _bad("classes")
    if isinstance(img_size, bool) or not isinstance(img_size, int) or img_size < 1:
        raise _bad("img_size")
    if isinstance(num_classes, bool) or not isinstance(num_classes, int):
        raise _bad("num_classes")
    if len(classes) != num_classes or num_classes < 2:
        raise _bad("classes do not match num_classes")
    if not isinstance(state, dict) or not all(
        isinstance(k, str) and isinstance(v, torch.Tensor) for k, v in state.items()
    ):
        raise _bad("state_dict")
    try:
        model = build_model(arch, num_classes, {"pretrained": False})
        model.load_state_dict(state, strict=True)
    except (TrainError, RuntimeError, ValueError, KeyError) as error:
        raise _bad("weights do not fit the architecture") from error
    model.eval()
    return ImageBundle(arch, classes, img_size, mean, std, model.cpu())
