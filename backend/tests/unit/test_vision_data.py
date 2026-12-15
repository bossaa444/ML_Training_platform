from pathlib import Path

import pytest
from PIL import Image

torch = pytest.importorskip("torch")
pytest.importorskip("torchvision")

from mltp.vision.data import (  # noqa: E402
    ImageFolderDataset,
    build_loader,
    eval_transform,
    open_rgb,
    train_transform,
)


def _make_images(root: Path) -> list[dict[str, object]]:
    (root / "cat").mkdir()
    (root / "dog").mkdir()
    Image.new("RGB", (30, 20), (200, 10, 10)).save(root / "cat" / "1.png")
    Image.new("RGB", (15, 40), (10, 200, 10)).save(root / "cat" / "2.jpg")
    Image.new("L", (8, 8), 128).save(root / "dog" / "1.png")
    Image.new("RGBA", (10, 10), (0, 0, 255, 0)).save(root / "dog" / "2.png")
    return [
        {"path": "cat/1.png", "label": "cat"},
        {"path": "cat/2.jpg", "label": "cat"},
        {"path": "dog/1.png", "label": "dog"},
        {"path": "dog/2.png", "label": "dog"},
    ]


def test_dataset_items_and_loader_batches(tmp_path: Path) -> None:
    rows = _make_images(tmp_path)
    ds = ImageFolderDataset(rows, tmp_path, {"cat": 0, "dog": 1}, eval_transform(32))
    assert len(ds) == 4
    tensor, label = ds[2]
    assert tuple(tensor.shape) == (3, 32, 32)
    assert tensor.dtype == torch.float32
    assert [ds[i][1] for i in range(4)] == [0, 0, 1, 1]

    loader = build_loader(ds, batch_size=3, shuffle=False, workers=0, pin_memory=False)
    batches = list(loader)
    assert [tuple(x.shape) for x, _ in batches] == [(3, 3, 32, 32), (1, 3, 32, 32)]
    assert batches[0][1].tolist() == [0, 0, 1]


def test_unlabeled_rows_give_minus_one(tmp_path: Path) -> None:
    Image.new("RGB", (12, 12), (1, 2, 3)).save(tmp_path / "a.png")
    ds = ImageFolderDataset([{"path": "a.png", "label": None}], tmp_path, {}, eval_transform(16))
    tensor, label = ds[0]
    assert label == -1
    assert tuple(tensor.shape) == (3, 16, 16)


def test_rgba_is_composited_on_white_and_cmyk_palette_convert(tmp_path: Path) -> None:
    Image.new("RGBA", (4, 4), (0, 0, 0, 0)).save(tmp_path / "t.png")
    assert open_rgb(tmp_path / "t.png").getpixel((0, 0)) == (255, 255, 255)
    Image.new("CMYK", (4, 4), (0, 0, 0, 0)).save(tmp_path / "c.jpg")
    assert open_rgb(tmp_path / "c.jpg").mode == "RGB"
    pal = Image.new("P", (4, 4), 0)
    pal.info["transparency"] = 0
    pal.save(tmp_path / "p.png", transparency=0)
    assert open_rgb(tmp_path / "p.png").mode == "RGB"


def test_train_transform_with_and_without_augment() -> None:
    img = Image.new("RGB", (50, 40), (100, 120, 140))
    for augment in (False, True):
        out = train_transform(24, augment)(img)
        assert tuple(out.shape) == (3, 24, 24)
    # no augmentation: deterministic
    plain = train_transform(24, False)
    assert torch.equal(plain(img), plain(img))
