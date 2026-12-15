from pathlib import Path

import pytest

pytest.importorskip("torch")
pytest.importorskip("torchvision")

import torch  # noqa: E402
from test_vision_train import make_spec  # noqa: E402

from mltp.vision import train  # noqa: E402
from mltp.vision.bundle import load_image_bundle  # noqa: E402
from mltp.vision.catalog import build_model  # noqa: E402
from mltp.vision.train import frozen_backbone, run_image_training  # noqa: E402


def test_frozen_backbone_is_every_leaf_but_the_final_layer() -> None:
    head_only = {"pretrained": True, "mode": "head_only"}
    model = build_model("resnet18", 3, head_only)

    frozen = frozen_backbone(model, "resnet18", head_only)

    assert frozen
    assert model.fc not in frozen
    assert all(m is not model.fc for m in frozen)
    assert any(isinstance(m, torch.nn.BatchNorm2d) for m in frozen)
    assert frozen_backbone(model, "resnet18", {"pretrained": True, "mode": "fine_tune"}) == []
    assert frozen_backbone(model, "resnet18", {"pretrained": False, "mode": "head_only"}) == []
    assert frozen_backbone(model, "custom_cnn", head_only) == []


def test_head_only_epoch_leaves_backbone_batchnorm_statistics_unchanged(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(train, "load_pretrained", lambda model, path: None)
    spec = make_spec(
        tmp_path,
        model_id="resnet18",
        pretrained_path=str(tmp_path / "unused.pth"),
        params={"pretrained": True, "mode": "head_only", "epochs": 1},
    )

    result = run_image_training(spec, lambda f, s: None, lambda line: None)

    bundle = load_image_bundle(Path(spec.out_dir) / "model.pt", result["model"]["sha256"])
    checked = 0
    for name, buffer in bundle.model.state_dict().items():
        if name.endswith("running_mean"):
            assert torch.equal(buffer, torch.zeros_like(buffer)), name
            checked += 1
        elif name.endswith("running_var"):
            assert torch.equal(buffer, torch.ones_like(buffer)), name
        elif name.endswith("num_batches_tracked"):
            assert int(buffer) == 0, name
    assert checked > 0
