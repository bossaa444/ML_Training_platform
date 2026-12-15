import hashlib
import importlib.util
import pickle
import sys
from pathlib import Path, PurePosixPath
from types import ModuleType

import pytest

from mltp.settings import Settings
from mltp.training.errors import TrainError
from mltp.vision.catalog import build_model
from mltp.vision.weights import DOWNLOAD_COMMAND, load_pretrained, weights_path

SCRIPT = Path(__file__).resolve().parents[3] / "scripts" / "download_pretrained.py"


def script() -> ModuleType:
    spec = importlib.util.spec_from_file_location("t4_download_pretrained", SCRIPT)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_weights_path_is_under_pretrained_torch(tmp_path: Path) -> None:
    settings = Settings(pretrained_dir=tmp_path / "pre")
    assert weights_path(settings, "resnet18") == tmp_path / "pre" / "torch" / "resnet18.pth"


def test_default_pretrained_dir_is_the_repo_folder() -> None:
    assert Settings().pretrained_dir.name == "pretrained"


def test_missing_file_names_the_command(tmp_path: Path) -> None:
    net = build_model("custom_cnn", 3, {})
    with pytest.raises(TrainError) as caught:
        load_pretrained(net, tmp_path / "resnet18.pth")
    assert caught.value.code == "training.pretrained_missing"
    assert caught.value.params == {"model": "resnet18", "command": DOWNLOAD_COMMAND}
    assert DOWNLOAD_COMMAND == "python scripts/download_pretrained.py image-torch"


def test_state_dict_round_trip_and_final_layer_is_left_alone(tmp_path: Path) -> None:
    import torch

    source = build_model("custom_cnn", 1000, {})  # the file has a different head size
    path = tmp_path / "custom_cnn.pth"
    torch.save(source.state_dict(), path)

    target = build_model("custom_cnn", 3, {})
    head_before = target.classifier[1].weight.clone()  # type: ignore[index, union-attr]
    load_pretrained(target, path)

    assert torch.equal(target.features.state_dict()["0.weight"], source.features[0].weight)  # type: ignore[index, union-attr, operator]
    assert torch.equal(target.classifier[1].weight, head_before)  # type: ignore[index, union-attr]
    assert target.classifier[1].weight.shape == (3, 128)  # type: ignore[index, union-attr]


def test_a_pickled_object_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "custom_cnn.pth"
    path.write_bytes(pickle.dumps(PurePosixPath("evil")))
    with pytest.raises(TrainError) as caught:
        load_pretrained(build_model("custom_cnn", 3, {}), path)
    assert caught.value.code == "training.pretrained_invalid"


def test_a_garbage_file_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "custom_cnn.pth"
    path.write_bytes(b"not a checkpoint")
    with pytest.raises(TrainError) as caught:
        load_pretrained(build_model("custom_cnn", 3, {}), path)
    assert caught.value.code == "training.pretrained_invalid"


def test_weights_for_another_architecture_are_refused(tmp_path: Path) -> None:
    import torch

    path = tmp_path / "resnet18.pth"
    torch.save(build_model("resnet18", 5, {}).state_dict(), path)
    with pytest.raises(TrainError) as caught:
        load_pretrained(build_model("custom_cnn", 3, {}), path)
    assert caught.value.code == "training.pretrained_invalid"


def test_a_shape_mismatch_outside_the_classifier_is_refused(tmp_path: Path) -> None:
    import torch

    state = build_model("custom_cnn", 3, {}).state_dict()
    state["features.0.weight"] = torch.zeros(4, 3, 3, 3)
    path = tmp_path / "custom_cnn.pth"
    torch.save(state, path)
    with pytest.raises(TrainError) as caught:
        load_pretrained(build_model("custom_cnn", 3, {}), path)
    assert caught.value.code == "training.pretrained_invalid"


def test_torchvision_head_is_replaced_on_load(tmp_path: Path) -> None:
    import torch

    path = tmp_path / "resnet18.pth"
    torch.save(build_model("resnet18", 1000, {}).state_dict(), path)
    net = build_model("resnet18", 2, {})
    load_pretrained(net, path)
    assert net.fc.out_features == 2  # type: ignore[union-attr]


# ---- scripts/download_pretrained.py ---------------------------------------------------------


def test_script_lists_the_torch_group() -> None:
    mod = script()
    assert set(mod.FILES["image-torch"]) == {
        "mobilenet_v2.pth",
        "resnet18.pth",
        "resnet50.pth",
        "efficientnet_b0.pth",
    }
    assert mod.SUBDIR["image-torch"] == "torch"
    assert "yolo" in mod.FILES and "image" in mod.FILES


def test_expected_prefix_comes_from_the_file_name() -> None:
    mod = script()
    assert mod.expected_prefix("https://x/models/resnet18-f37072fd.pth") == "f37072fd"
    assert mod.expected_prefix("https://x/efficientnet_b0_rwightman-7f5810bc.pth") == "7f5810bc"
    assert mod.expected_prefix("https://x/v8.2.0/yolov8n.pt") is None
    for name, url in mod.FILES["image-torch"].items():
        assert mod.expected_prefix(url), name


def test_verify_prefix_accepts_match_and_rejects_mismatch(tmp_path: Path) -> None:
    mod = script()
    path = tmp_path / "w.pth"
    path.write_bytes(b"some weights")
    digest = hashlib.sha256(b"some weights").hexdigest()
    assert mod.verify_prefix(path, digest[:8])
    assert mod.verify_prefix(path, None)
    assert not mod.verify_prefix(path, "0" * 8 if not digest.startswith("0" * 8) else "f" * 8)


def test_download_discards_a_file_with_the_wrong_hash(tmp_path: Path) -> None:
    mod = script()
    source = tmp_path / "resnet18-00000000.pth"
    source.write_bytes(b"tampered")
    dest = tmp_path / "out" / "resnet18.pth"
    with pytest.raises(SystemExit):
        mod.download(source.as_uri(), dest)
    assert not dest.exists()
    assert not list(dest.parent.glob("*.part"))


def test_download_keeps_a_file_with_the_right_hash(tmp_path: Path) -> None:
    mod = script()
    prefix = hashlib.sha256(b"genuine").hexdigest()[:8]
    source = tmp_path / f"resnet18-{prefix}.pth"
    source.write_bytes(b"genuine")
    dest = tmp_path / "out" / "resnet18.pth"
    mod.download(source.as_uri(), dest)
    assert dest.read_bytes() == b"genuine"
