"""Is PyTorch installed? Answered without importing it at module level, so the app starts without
the ``vision`` extra."""

import importlib
from importlib import metadata

from mltp.training.errors import TrainError


def require_torch() -> None:
    """Raise ``training.library_missing`` unless ``torch`` and ``torchvision`` can be imported."""
    for name in ("torch", "torchvision"):
        try:
            importlib.import_module(name)
        except ImportError as exc:
            raise TrainError("training.library_missing", {"library": name}, str(exc)) from exc


def torch_info() -> dict[str, str] | None:
    """The installed torch version, read from package metadata. ``None`` if not installed."""
    try:
        return {"version": metadata.version("torch")}
    except metadata.PackageNotFoundError:
        return None
