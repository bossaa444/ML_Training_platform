from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from mltp.main import create_app
from mltp.settings import Settings
from mltp.training.errors import TrainError
from mltp.training.params import ParamSpec, check_value
from mltp.vision.catalog import (
    FINAL_LAYER,
    IMAGE_CATALOG,
    build_model,
    describe_image_catalog,
    image_defaults_for,
    image_model_def,
    load_image_defaults,
    load_image_overrides,
    resolve_image_params,
)

CONFIG = Path(__file__).resolve().parents[3] / "config" / "models.yaml"
IDS = ["mobilenet_v2", "resnet18", "resnet50", "efficientnet_b0", "custom_cnn"]


def code_of(call, *args) -> str:  # type: ignore[no-untyped-def]
    with pytest.raises(TrainError) as caught:
        call(*args)
    return caught.value.code


def test_catalog_lists_the_five_models() -> None:
    assert list(IMAGE_CATALOG) == IDS
    assert all(m.tasks == ("image_classification",) for m in IMAGE_CATALOG.values())
    assert [m["id"] for m in describe_image_catalog()] == IDS


def test_defaults() -> None:
    assert resolve_image_params("resnet18", None) == {
        "img_size": 224,
        "batch_size": 32,
        "epochs": 10,
        "learning_rate": 0.001,
        "mode": "head_only",
        "pretrained": True,
        "augment": True,
        "patience": 0,
    }
    assert resolve_image_params("custom_cnn", None)["pretrained"] is False


def test_description_has_params_and_defaults() -> None:
    entry = describe_image_catalog()[0]
    names = [p["name"] for p in entry["params"]["image_classification"]]
    assert "img_size" in names and "pretrained" in names
    assert entry["defaults"]["image_classification"]["epochs"] == 10


def test_user_values_win() -> None:
    got = resolve_image_params("resnet50", {"epochs": 3, "mode": "fine_tune", "augment": False})
    assert (got["epochs"], got["mode"], got["augment"]) == (3, "fine_tune", False)


@pytest.mark.parametrize(
    "given",
    [{"img_size": 63}, {"img_size": 513}, {"batch_size": 0}, {"epochs": 101}, {"patience": 51},
     {"learning_rate": 2.0}, {"learning_rate": 1e-7}],
)  # fmt: skip
def test_out_of_range(given: dict[str, float]) -> None:
    assert code_of(resolve_image_params, "resnet18", given) == "training.param_out_of_range"


def test_unknown_param_and_models() -> None:
    assert code_of(resolve_image_params, "resnet18", {"dropout": 0.1}) == "training.unknown_param"
    assert code_of(resolve_image_params, "vgg16", None) == "training.unknown_model"


@pytest.mark.parametrize(
    "given",
    [{"mode": "all"}, {"pretrained": "yes"}, {"augment": 1}, {"epochs": 2.5}, {"epochs": True}],
)
def test_invalid_values(given: dict[str, object]) -> None:
    assert code_of(resolve_image_params, "resnet18", given) == "training.param_invalid"


def test_bool_kind_accepts_only_booleans() -> None:
    spec = ParamSpec("flag", "bool", True)
    assert check_value(spec, False, "t") is False
    assert code_of(check_value, spec, 0, "t") == "training.param_invalid"


def test_yaml_override_applied_and_bad_values_ignored(tmp_path: Path) -> None:
    path = tmp_path / "models.yaml"
    path.write_text(
        "image:\n  default: {test_size: 0.3, validation_split: 9, seed: 7}\n"
        "  models:\n    resnet18: {epochs: 4, img_size: 9999, mode: nope, bogus: 1}\n",
        encoding="utf-8",
    )
    overrides = load_image_overrides(path)
    got = image_defaults_for(image_model_def("resnet18"), overrides)
    assert got["epochs"] == 4
    assert got["img_size"] == 224 and got["mode"] == "head_only"
    assert "bogus" not in got
    assert load_image_defaults(path) == {"test_size": 0.3, "validation_split": 0.2, "seed": 7}


def test_missing_or_broken_yaml_gives_code_defaults(tmp_path: Path) -> None:
    broken = tmp_path / "bad.yaml"
    broken.write_text("image: [unclosed", encoding="utf-8")
    for path in (None, tmp_path / "none.yaml", broken):
        assert load_image_overrides(path) == {}
        assert load_image_defaults(path) == {"test_size": 0.2, "validation_split": 0.2, "seed": 42}


def test_shipped_config_matches_the_catalog() -> None:
    overrides = load_image_overrides(CONFIG)
    assert set(overrides) == set(IDS)
    for model_id, values in overrides.items():
        assert resolve_image_params(model_id, values)  # every shipped value is valid
    assert load_image_defaults(CONFIG) == {"test_size": 0.2, "validation_split": 0.2, "seed": 42}


@pytest.mark.parametrize("model_id", IDS)
def test_forward_pass_gives_one_row_per_image(model_id: str) -> None:
    import torch

    net = build_model(model_id, 4, resolve_image_params(model_id, None))
    net.eval()
    with torch.no_grad():
        assert net(torch.rand(2, 3, 64, 64)).shape == (2, 4)


def _counts(net: object) -> tuple[int, int]:
    params = list(net.named_parameters())  # type: ignore[attr-defined]
    trainable = sum(p.numel() for _, p in params if p.requires_grad)
    return trainable, sum(p.numel() for _, p in params)


@pytest.mark.parametrize("model_id", ["mobilenet_v2", "resnet18", "resnet50", "efficientnet_b0"])
def test_head_only_trains_just_the_final_layer(model_id: str) -> None:
    net = build_model(model_id, 3, {"mode": "head_only", "pretrained": True})
    names = {n for n, p in net.named_parameters() if p.requires_grad}
    prefix = FINAL_LAYER[model_id]
    assert names == {f"{prefix}.weight", f"{prefix}.bias"}
    trainable, total = _counts(net)
    assert 0 < trainable < total


@pytest.mark.parametrize("model_id", IDS)
def test_fine_tune_trains_everything(model_id: str) -> None:
    net = build_model(model_id, 3, {"mode": "fine_tune", "pretrained": True})
    trainable, total = _counts(net)
    assert trainable == total


def test_custom_cnn_and_unpretrained_models_always_train_everything() -> None:
    for model_id, params in (
        ("custom_cnn", {"mode": "head_only"}),
        ("resnet18", {"mode": "head_only", "pretrained": False}),
    ):
        trainable, total = _counts(build_model(model_id, 3, params))
        assert trainable == total


def test_build_refuses_unknown_model() -> None:
    assert code_of(build_model, "vgg16", 3, {}) == "training.unknown_model"


def test_models_endpoint_serves_the_image_catalog(tmp_path: Path) -> None:
    settings = Settings(
        data_dir=tmp_path / "data", frontend_dir=tmp_path / "none", duckdb_memory_limit="512MB"
    )
    with TestClient(create_app(settings)) as client:
        models = client.get("/api/training/models", params={"task": "image_classification"}).json()
        assert [m["id"] for m in models] == IDS
        tabular = client.get("/api/training/models").json()
        assert "random_forest" in {m["id"] for m in tabular}
        assert not {m["id"] for m in tabular} & set(IDS)
