"""Where the pretrained ImageNet weights live and how they are loaded.

The files are plain ``.pth`` state dicts saved by ``scripts/download_pretrained.py image-torch``.
They are opened with ``torch.load(weights_only=True)``, so a file cannot run code, and nothing is
downloaded while a run is going (the server may have no internet).
"""

from pathlib import Path
from typing import TYPE_CHECKING, Any

from mltp.settings import Settings
from mltp.training.errors import TrainError

if TYPE_CHECKING:
    from torch import nn

DOWNLOAD_COMMAND = "python scripts/download_pretrained.py image-torch"


def weights_path(settings: Settings, model_id: str) -> Path:
    """``<pretrained dir>/torch/<model_id>.pth``."""
    return settings.pretrained_dir / "torch" / f"{model_id}.pth"


def _final_layer_prefix(model: "nn.Module") -> str:
    """Name of the last layer that has parameters, for example ``fc.`` or ``classifier.1.``."""
    names = [name for name, _ in model.named_parameters()]
    if not names:
        raise TrainError("training.pretrained_invalid", {"model": ""})
    return names[-1].rsplit(".", 1)[0] + "."


def load_pretrained(model: "nn.Module", path: Path) -> None:
    """Load ImageNet weights into every layer of ``model`` except its final classifier.

    The classifier has a different number of outputs than the file, so its keys are dropped
    before loading; every other key must match in name and shape.
    """
    import torch

    model_id = path.stem
    if not path.is_file():
        raise TrainError(
            "training.pretrained_missing", {"model": model_id, "command": DOWNLOAD_COMMAND}
        )
    invalid = TrainError("training.pretrained_invalid", {"model": model_id})
    try:
        state: Any = torch.load(path, map_location="cpu", weights_only=True)
    except Exception as error:  # a pickled object, a truncated or foreign file
        raise invalid from error
    if not isinstance(state, dict) or not all(isinstance(k, str) for k in state):
        raise invalid

    prefix = _final_layer_prefix(model)
    kept = {k: v for k, v in state.items() if not k.startswith(prefix)}
    try:
        result = model.load_state_dict(kept, strict=False)
    except Exception as error:  # a shape mismatch outside the classifier
        raise invalid from error
    stray = [k for k in result.missing_keys if not k.startswith(prefix)]
    if stray or result.unexpected_keys:
        raise invalid
