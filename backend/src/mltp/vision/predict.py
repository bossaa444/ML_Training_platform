"""Predict with a trained image model: decode, transform, softmax, top-k.

Single images are always scored on the CPU: one forward pass of a small model takes a few
milliseconds there, and the model cache then never holds GPU memory between requests. Batch jobs
use ``pick_predict_device``.
"""

import warnings
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import TYPE_CHECKING, Any, BinaryIO

from PIL import Image

from mltp.settings import Settings
from mltp.vision.data import to_rgb
from mltp.vision.images import ALLOWED_FORMATS, ImageSkip
from mltp.vision.runtime import require_torch

if TYPE_CHECKING:
    from mltp.vision.bundle import ImageBundle

DEFAULT_TOP_K = 3
MAX_TOP_K = 50


def pick_predict_device(settings: Settings) -> str:
    """``"cuda"`` only when the server setting allows a GPU and torch sees one in this process,
    else ``"cpu"``. Used by batch jobs; single-image requests stay on the CPU."""
    if settings.gpu == "off":
        return "cpu"
    require_torch()
    import torch

    return "cuda" if torch.cuda.is_available() else "cpu"


def read_rgb(source: str | Path | BinaryIO, max_pixels: int) -> Image.Image:
    """Open an image from a path or file object and return it fully loaded as RGB.

    Raises ``ImageSkip`` (``corrupt``, ``too_large`` or ``unsupported``). The size is checked
    from the header before any pixel is decoded.
    """
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("error", Image.DecompressionBombWarning)
            with Image.open(source) as img:
                if img.format not in ALLOWED_FORMATS:
                    raise ImageSkip("unsupported")
                width, height = img.size
                if width * height > max_pixels:
                    raise ImageSkip("too_large")
                img.load()
                return to_rgb(img)
    except ImageSkip:
        raise
    except (Image.DecompressionBombError, Image.DecompressionBombWarning) as exc:
        raise ImageSkip("too_large") from exc
    except (OSError, SyntaxError, ValueError, EOFError, MemoryError, OverflowError) as exc:
        raise ImageSkip("corrupt") from exc


def bundle_transform(bundle: "ImageBundle") -> Callable[[Image.Image], Any]:
    """Resize to the training size, to tensor, normalise with the model's own mean and std.
    No augmentation."""
    require_torch()
    from torchvision import transforms as T  # type: ignore[import-untyped]

    composed: Callable[[Image.Image], Any] = T.Compose(
        [
            T.Resize((bundle.img_size, bundle.img_size)),
            T.ToTensor(),
            T.Normalize(bundle.mean, bundle.std),
        ]
    )
    return composed


def predict_probabilities(
    bundle: "ImageBundle", tensor_batch: Any, device: str = "cpu"
) -> list[list[float]]:
    """Class probabilities (one list per image, in the order of ``bundle.classes``).

    The softmax is computed in float64 so each row sums to 1 within about 1e-15. With a non-CPU
    ``device`` the bundle's model is moved there, so do not use it on a shared cached bundle.
    """
    require_torch()
    import torch

    model = bundle.model
    if device != "cpu":
        model = model.to(device)
    model.eval()
    with torch.no_grad():
        logits = model(tensor_batch.to(device))
        probabilities = torch.softmax(logits.double(), dim=1)
    rows: list[list[float]] = probabilities.cpu().tolist()
    return rows


def top_k(
    classes: Sequence[str], probabilities: Sequence[float], k: int
) -> list[tuple[str, float]]:
    """The ``min(k, len(classes))`` most probable classes, most probable first. Ties keep the
    class order."""
    order = sorted(range(len(classes)), key=lambda i: (-probabilities[i], i))
    return [(classes[i], probabilities[i]) for i in order[: max(0, k)]]


def predict_image(
    bundle: "ImageBundle", image_bytes: bytes, k: int, max_pixels: int
) -> list[tuple[str, float]]:
    """Top-``k`` classes for one encoded image. Raises ``ImageSkip`` if it cannot be used."""
    import io

    image = read_rgb(io.BytesIO(image_bytes), max_pixels)
    tensor = bundle_transform(bundle)(image).unsqueeze(0)
    probabilities = predict_probabilities(bundle, tensor)[0]
    return top_k(bundle.classes, probabilities, k)
