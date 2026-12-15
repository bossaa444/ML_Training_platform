"""The image models that can be trained, their parameters and how to build them.

Parameters use the same ``ParamSpec`` and checks as the tabular catalog, so the error codes are
identical. PyTorch and torchvision are imported only when a model is built, so listing the
catalog stays instant and works without the ``vision`` extra.

Final layer of each architecture (the one replaced by ``num_classes`` outputs and the only one
trained in ``head_only`` mode):

* ``mobilenet_v2``     ``classifier[1]``  (Linear)
* ``resnet18``         ``fc``             (Linear)
* ``resnet50``         ``fc``             (Linear)
* ``efficientnet_b0``  ``classifier[1]``  (Linear)
* ``custom_cnn``       ``classifier[1]``  (Linear)
"""

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any

import yaml

from mltp.training.errors import TrainError
from mltp.training.params import ParamSpec, check_value, validate_params

if TYPE_CHECKING:
    from torch import nn

TASK = "image_classification"
MODES = ("head_only", "fine_tune")

# The dotted name of each architecture's final layer, as used by ``named_parameters``.
FINAL_LAYER = {
    "mobilenet_v2": "classifier.1",
    "resnet18": "fc",
    "resnet50": "fc",
    "efficientnet_b0": "classifier.1",
    "custom_cnn": "classifier.1",
}


def _params(pretrained_default: bool) -> list[ParamSpec]:
    return [
        ParamSpec("img_size", "int", 224, 64, 512),
        ParamSpec("batch_size", "int", 32, 1, 256),
        ParamSpec("epochs", "int", 10, 1, 100),
        ParamSpec("learning_rate", "float", 0.001, 1e-5, 1.0),
        ParamSpec("mode", "choice", "head_only", choices=MODES),
        ParamSpec("pretrained", "bool", pretrained_default),
        ParamSpec("augment", "bool", True),
        ParamSpec("patience", "int", 0, 0, 50),  # 0 = no early stopping
    ]


@dataclass(frozen=True)
class ImageModelDef:
    id: str
    complexity: int  # 1 easy ... 4 very hard
    params: list[ParamSpec]
    pretrained: bool  # whether ImageNet weights exist for it
    note: str = ""
    tasks: tuple[str, ...] = (TASK,)

    def specs(self, task: str = TASK) -> list[ParamSpec]:
        return list(self.params)


IMAGE_CATALOG: dict[str, ImageModelDef] = {
    d.id: d
    for d in [
        ImageModelDef("mobilenet_v2", 1, _params(True), True, note="small and fast on a CPU"),
        ImageModelDef("resnet18", 2, _params(True), True),
        ImageModelDef("resnet50", 3, _params(True), True, note="slow on a CPU"),
        ImageModelDef("efficientnet_b0", 3, _params(True), True),
        ImageModelDef(
            "custom_cnn",
            1,
            _params(False),
            False,
            note="small network trained from scratch; 'pretrained' and 'mode' are ignored",
        ),
    ]
}


def image_model_def(model_id: str, task: str = TASK) -> ImageModelDef:
    found = IMAGE_CATALOG.get(model_id)
    if found is None:
        raise TrainError("training.unknown_model", {"model": model_id})
    if task not in found.tasks:
        raise TrainError("training.model_not_for_task", {"model": model_id, "task": task})
    return found


# ---- config/models.yaml ---------------------------------------------------------------------


def _image_section(path: Path | None) -> dict[str, Any]:
    if path is None or not path.is_file():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return {}
    section = data.get("image") if isinstance(data, dict) else None
    return section if isinstance(section, dict) else {}


def load_image_overrides(path: Path | None) -> dict[str, dict[str, Any]]:
    """``{model: {param: value}}`` from ``image.models`` in the config file."""
    models = _image_section(path).get("models")
    if not isinstance(models, dict):
        return {}
    return {k: v for k, v in models.items() if isinstance(k, str) and isinstance(v, dict)}


def load_image_defaults(path: Path | None) -> dict[str, Any]:
    """``test_size``, ``validation_split`` and ``seed`` a new image run starts with."""
    found: dict[str, Any] = {"test_size": 0.2, "validation_split": 0.2, "seed": 42}
    default = _image_section(path).get("default")
    if not isinstance(default, dict):
        return found
    for key in ("test_size", "validation_split"):
        value = default.get(key)
        if isinstance(value, float) and 0.05 <= value <= 0.5:
            found[key] = value
    seed = default.get("seed")
    if isinstance(seed, int) and not isinstance(seed, bool) and 0 <= seed <= 2**31 - 1:
        found["seed"] = seed
    return found


def image_defaults_for(
    model: ImageModelDef, overrides: dict[str, dict[str, Any]] | None = None
) -> dict[str, Any]:
    """Default of every parameter: the code's, then the config file's if inside the limits."""
    values = {p.name: p.default for p in model.params}
    wanted = (overrides or {}).get(model.id, {})
    for spec in model.params:
        if spec.name in wanted:
            try:
                values[spec.name] = check_value(spec, wanted[spec.name], TASK)
            except TrainError:
                continue
    return values


def resolve_image_params(
    model_id: str,
    given: dict[str, Any] | None,
    overrides: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Validated parameters for an image run: defaults with the user's choices on top."""
    model = image_model_def(model_id)
    return validate_params(model.params, image_defaults_for(model, overrides), given, TASK)


def describe_image_catalog(
    overrides: dict[str, dict[str, Any]] | None = None,
) -> list[dict[str, Any]]:
    """The image catalog in the same shape as the tabular one."""
    return [
        {
            "id": m.id,
            "tasks": list(m.tasks),
            "complexity": m.complexity,
            "gpu": True,
            "note": m.note,
            "params": {TASK: [p.describe(TASK) for p in m.params]},
            "defaults": {TASK: image_defaults_for(m, overrides)},
        }
        for m in IMAGE_CATALOG.values()
    ]


# ---- building -------------------------------------------------------------------------------


def _custom_cnn(num_classes: int) -> "nn.Module":
    from torch import nn

    def block(cin: int, cout: int) -> list[nn.Module]:
        return [
            nn.Conv2d(cin, cout, 3, padding=1, bias=False),
            nn.BatchNorm2d(cout),
            nn.ReLU(inplace=True),
            nn.MaxPool2d(2),
        ]

    class CustomCNN(nn.Module):
        def __init__(self) -> None:
            super().__init__()
            self.features = nn.Sequential(
                *block(3, 32), *block(32, 64), *block(64, 128), nn.AdaptiveAvgPool2d(1)
            )
            self.classifier = nn.Sequential(nn.Dropout(0.5), nn.Linear(128, num_classes))

        def forward(self, x: Any) -> Any:
            return self.classifier(self.features(x).flatten(1))

    return CustomCNN()


def _torchvision(model_id: str, num_classes: int) -> "nn.Module":
    from torch import nn
    from torchvision import models  # type: ignore[import-untyped]

    net: Any = getattr(models, model_id)(weights=None)
    if model_id.startswith("resnet"):
        net.fc = nn.Linear(net.fc.in_features, num_classes)
    else:  # mobilenet_v2, efficientnet_b0
        net.classifier[1] = nn.Linear(net.classifier[1].in_features, num_classes)
    result: nn.Module = net
    return result


def build_model(model_id: str, num_classes: int, params: dict[str, Any]) -> "nn.Module":
    """An untrained network with ``num_classes`` outputs (weights are loaded separately).

    ``head_only`` freezes everything except the final layer, but only for a pretrained
    architecture: a frozen random backbone cannot learn, so without pretrained weights (and for
    ``custom_cnn``) every layer is trained.
    """
    image_model_def(model_id)
    if num_classes < 2:
        raise TrainError("training.param_invalid", {"param": "num_classes"})
    net = (
        _custom_cnn(num_classes)
        if model_id == "custom_cnn"
        else _torchvision(model_id, num_classes)
    )
    freeze = (
        model_id != "custom_cnn"
        and params.get("pretrained", True)
        and params.get("mode", "head_only") == "head_only"
    )
    if freeze:
        final = FINAL_LAYER[model_id] + "."
        for name, p in net.named_parameters():
            p.requires_grad = name.startswith(final)
    return net
