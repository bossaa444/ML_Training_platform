"""Saving and loading an image model bundle."""

from pathlib import Path
from typing import Any

import pytest
import torch

from mltp.training.bundle import file_sha256
from mltp.training.errors import ModelIntegrityError
from mltp.vision.bundle import load_image_bundle, save_image_bundle
from mltp.vision.catalog import build_model

MEAN = [0.485, 0.456, 0.406]
STD = [0.229, 0.224, 0.225]


def make(path: Path, classes: list[str], **over: Any) -> tuple[str, torch.nn.Module]:
    net = build_model("custom_cnn", len(classes), {"pretrained": False})
    args: dict[str, Any] = {
        "arch": "custom_cnn",
        "classes": classes,
        "img_size": 32,
        "mean": MEAN,
        "std": STD,
        "state_dict": net.state_dict(),
    }
    args.update(over)
    sha, _ = save_image_bundle(path, **args)
    return sha, net


def test_round_trip_same_outputs(tmp_path: Path) -> None:
    path = tmp_path / "m.pt"
    sha, net = make(path, ["a", "b", "c"])
    net.eval()
    x = torch.randn(4, 3, 32, 32)
    bundle = load_image_bundle(path, sha)
    assert bundle.classes == ["a", "b", "c"]
    assert bundle.img_size == 32 and bundle.mean == MEAN and bundle.std == STD
    assert not bundle.model.training
    with torch.no_grad():
        assert torch.equal(bundle.model(x), net(x))


def test_save_returns_sha_and_size(tmp_path: Path) -> None:
    path = tmp_path / "m.pt"
    sha, _ = make(path, ["a", "b"])
    assert sha == file_sha256(path)


def test_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ModelIntegrityError):
        load_image_bundle(tmp_path / "none.pt", "0" * 64)


def test_sha_mismatch(tmp_path: Path) -> None:
    path = tmp_path / "m.pt"
    make(path, ["a", "b"])
    with pytest.raises(ModelIntegrityError):
        load_image_bundle(path, "0" * 64)


def test_wrong_arch_name(tmp_path: Path) -> None:
    path = tmp_path / "m.pt"
    sha, _ = make(path, ["a", "b"], arch="not_a_model")
    with pytest.raises(ModelIntegrityError):
        load_image_bundle(path, sha)


def test_classes_num_classes_mismatch(tmp_path: Path) -> None:
    path = tmp_path / "m.pt"
    net = build_model("custom_cnn", 3, {"pretrained": False})
    payload = {
        "format": 1,
        "arch": "custom_cnn",
        "classes": ["a", "b"],
        "img_size": 32,
        "mean": MEAN,
        "std": STD,
        "num_classes": 3,
        "state_dict": net.state_dict(),
    }
    torch.save(payload, path)
    with pytest.raises(ModelIntegrityError):
        load_image_bundle(path, file_sha256(path))


def test_state_dict_not_fitting_arch(tmp_path: Path) -> None:
    path = tmp_path / "m.pt"
    other = build_model("custom_cnn", 5, {"pretrained": False})
    sha, _ = make(path, ["a", "b"], state_dict=other.state_dict())
    with pytest.raises(ModelIntegrityError):
        load_image_bundle(path, sha)


def test_missing_key(tmp_path: Path) -> None:
    path = tmp_path / "m.pt"
    torch.save({"format": 1, "arch": "custom_cnn"}, path)
    with pytest.raises(ModelIntegrityError):
        load_image_bundle(path, file_sha256(path))


class _Evil:
    marker: Path

    def __reduce__(self) -> tuple[Any, ...]:
        return (Path(self.marker).write_text, ("pwned",))


def test_pickled_object_refused_and_not_executed(tmp_path: Path) -> None:
    marker = tmp_path / "marker.txt"
    evil = _Evil()
    evil.marker = marker
    path = tmp_path / "m.pt"
    torch.save({"format": 1, "payload": evil}, path)
    marker.unlink(missing_ok=True)  # saving does not run __reduce__'s result
    # Wrong fingerprint: refused before torch reads anything.
    with pytest.raises(ModelIntegrityError):
        load_image_bundle(path, "0" * 64)
    assert not marker.exists()
    # Right fingerprint: weights_only refuses the object.
    with pytest.raises(ModelIntegrityError):
        load_image_bundle(path, file_sha256(path))
    assert not marker.exists()
