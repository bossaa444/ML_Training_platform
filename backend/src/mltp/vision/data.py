"""Image dataset and transforms for training and prediction. torch/torchvision are imported
inside functions so importing this module works without the ``vision`` extra."""

from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from PIL import Image

from mltp.vision.runtime import require_torch

IMAGENET_MEAN = (0.485, 0.456, 0.406)
IMAGENET_STD = (0.229, 0.224, 0.225)


def to_rgb(img: Image.Image) -> Image.Image:
    """Convert any Pillow image (L, P with or without transparency, RGBA, CMYK, ...) to RGB.
    Transparent pixels are composited onto white."""
    if img.mode == "P" and "transparency" in img.info:
        img = img.convert("RGBA")
    if img.mode in ("RGBA", "LA"):
        rgba = img.convert("RGBA")
        background = Image.new("RGBA", rgba.size, (255, 255, 255, 255))
        return Image.alpha_composite(background, rgba).convert("RGB")
    return img.convert("RGB")


def open_rgb(path: str | Path) -> Image.Image:
    """Open an image file and return it fully loaded as RGB."""
    with Image.open(path) as img:
        img.load()
        return to_rgb(img)


def eval_transform(img_size: int) -> Callable[[Image.Image], Any]:
    """Resize to (S, S), ToTensor, Normalize. No augmentation."""
    require_torch()
    from torchvision import transforms as T  # type: ignore[import-untyped]

    composed: Callable[[Image.Image], Any] = T.Compose(
        [
            T.Resize((img_size, img_size)),
            T.ToTensor(),
            T.Normalize(IMAGENET_MEAN, IMAGENET_STD),
        ]
    )
    return composed


def train_transform(img_size: int, augment: bool) -> Callable[[Image.Image], Any]:
    """Like ``eval_transform``; with ``augment`` adds flip, rotation (10 deg) and colour jitter."""
    require_torch()
    from torchvision import transforms as T

    steps: list[Any] = [T.Resize((img_size, img_size))]
    if augment:
        steps += [
            T.RandomHorizontalFlip(),
            T.RandomRotation(10),
            T.ColorJitter(0.1, 0.1, 0.1),
        ]
    steps += [T.ToTensor(), T.Normalize(IMAGENET_MEAN, IMAGENET_STD)]
    composed: Callable[[Image.Image], Any] = T.Compose(steps)
    return composed


class ImageFolderDataset:
    """Map-style dataset over manifest rows (``path`` relative to ``images_dir``, ``label``).

    ``__getitem__`` returns ``(tensor, label_index)``; rows without a label (``None``) give -1.
    """

    def __init__(
        self,
        rows: Sequence[Mapping[str, Any]],
        images_dir: str | Path,
        class_to_idx: Mapping[str, int],
        transform: Callable[[Image.Image], Any],
    ) -> None:
        self.rows = rows
        self.images_dir = Path(images_dir)
        self.class_to_idx = class_to_idx
        self.transform = transform

    def __len__(self) -> int:
        return len(self.rows)

    def __getitem__(self, index: int) -> tuple[Any, int]:
        row = self.rows[index]
        image = open_rgb(self.images_dir / str(row["path"]))
        label = row.get("label")
        target = -1 if label is None else self.class_to_idx[str(label)]
        return self.transform(image), target


def build_loader(
    dataset: Any, batch_size: int, shuffle: bool, workers: int, pin_memory: bool
) -> Any:
    """A ``torch.utils.data.DataLoader`` over ``dataset``."""
    require_torch()
    from torch.utils.data import DataLoader

    return DataLoader(
        dataset,
        batch_size=batch_size,
        shuffle=shuffle,
        num_workers=workers,
        pin_memory=pin_memory,
        persistent_workers=workers > 0,
    )
