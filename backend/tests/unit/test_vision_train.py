import json
import time
from pathlib import Path
from typing import Any

import duckdb
import pytest

pytest.importorskip("torch")
pytest.importorskip("torchvision")

from PIL import Image  # noqa: E402

from mltp.training.errors import TrainError  # noqa: E402
from mltp.training.runner import RunCancelled, run_in_process  # noqa: E402
from mltp.vision.bundle import load_image_bundle  # noqa: E402
from mltp.vision.spec import ImageSpec  # noqa: E402
from mltp.vision.train import run_image_training, should_stop_early  # noqa: E402

COLORS = {"blue": (20, 40, 220), "green": (30, 200, 40), "red": (220, 30, 30)}


def make_images(root: Path, per_class: int = 12, size: int = 32) -> tuple[Path, Path]:
    """Solid-colour images in three classes, and their Manifest. Returns (manifest, images_dir)."""
    images = root / "images"
    rows: list[tuple[str, str]] = []
    for index, (label, color) in enumerate(COLORS.items()):
        folder = images / str(index)
        folder.mkdir(parents=True, exist_ok=True)
        for n in range(per_class):
            tweak = tuple(min(255, c + n) for c in color)
            Image.new("RGB", (size, size), tweak).save(folder / f"{n}.png")
            rows.append((f"{index}/{n}.png", label))
    manifest = root / "data.parquet"
    con = duckdb.connect()
    con.execute("CREATE TABLE m (path VARCHAR, label VARCHAR)")
    con.executemany("INSERT INTO m VALUES (?, ?)", rows)
    con.execute(f"COPY m TO '{manifest.as_posix()}' (FORMAT PARQUET)")
    con.close()
    return manifest, images


def make_spec(root: Path, **changes: Any) -> ImageSpec:
    manifest, images = make_images(root)
    params = {
        "img_size": 64,
        "batch_size": 8,
        "epochs": 3,
        "learning_rate": 0.01,
        "mode": "head_only",
        "pretrained": False,
        "augment": False,
        "patience": 0,
    }
    params |= changes.pop("params", {})
    fields: dict[str, Any] = {
        "manifest_path": str(manifest),
        "images_dir": str(images),
        "classes": sorted(COLORS),
        "model_id": "custom_cnn",
        "params": params,
        "test_size": 0.2,
        "validation_split": 0.2,
        "seed": 7,
        "device": "cpu",
        "workers": 0,
        "out_dir": str(root / "out"),
    }
    return ImageSpec(**(fields | changes))


def test_training_scores_saves_and_reports_progress(tmp_path: Path) -> None:
    spec = make_spec(tmp_path, params={"epochs": 5})
    reports: list[tuple[float, str]] = []
    lines: list[str] = []

    result = run_image_training(spec, lambda f, s: reports.append((f, s)), lines.append)

    assert result["metrics"]["accuracy"] >= 0.8
    assert result["metrics"]["train_score"] is not None
    matrix = result["report"]["confusion_matrix"]
    assert matrix["labels"] == ["blue", "green", "red"]
    assert sum(map(sum, matrix["matrix"])) == result["data"]["images_test"]
    data = result["data"]
    assert data["images_total"] == 36
    assert data["images_train"] + data["images_val"] + data["images_test"] == 36
    assert [c["count"] for c in data["classes"]] == [12, 12, 12]
    assert len(result["report"]["history"]) == data["epochs_run"] == 5
    assert set(result["report"]["history"][0]) == {
        "epoch",
        "train_loss",
        "val_loss",
        "train_acc",
        "val_acc",
    }
    assert 1 <= data["best_epoch"] <= 5

    model = result["model"]
    assert model["device"] == "cpu" and model["gpu_fallback"] is False
    assert set(model["versions"]) == {"torch", "torchvision"}
    path = Path(spec.out_dir) / "model.pt"
    assert model["file"] == "model.pt" and model["bytes"] == path.stat().st_size
    bundle = load_image_bundle(path, model["sha256"])  # raises if the fingerprint is wrong
    assert bundle.classes == ["blue", "green", "red"] and bundle.img_size == 64
    assert json.loads((Path(spec.out_dir) / "result.json").read_text("utf-8"))["metrics"]

    fractions = [f for f, _ in reports]
    assert fractions == sorted(fractions)
    assert fractions[-1] == 1.0
    assert any(s == "epoch 2/5" for _, s in reports)
    assert len([ln for ln in lines if ln.startswith("epoch ")]) == 5


def test_early_stopping_rule() -> None:
    assert not should_stop_early(5, 0)  # patience 0 never stops
    assert not should_stop_early(0, 1)
    assert should_stop_early(1, 1)
    assert not should_stop_early(2, 3)
    assert should_stop_early(3, 3)


def test_training_stops_early_when_the_score_does_not_improve(tmp_path: Path) -> None:
    # the smallest learning rate cannot gain after the first epochs; patience 1 ends the run
    spec = make_spec(tmp_path, params={"epochs": 12, "patience": 1, "learning_rate": 0.00001})

    result = run_image_training(spec, lambda *_: None, lambda _: None)

    assert result["data"]["epochs_run"] < 12
    assert len(result["report"]["history"]) == result["data"]["epochs_run"]


def test_a_gpu_request_without_a_gpu_falls_back_to_the_cpu(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import torch

    monkeypatch.setattr(torch.cuda, "is_available", lambda: False)
    spec = make_spec(tmp_path, device="cuda", params={"epochs": 1})

    result = run_image_training(spec, lambda *_: None, lambda _: None)

    assert result["model"]["device"] == "cpu"
    assert result["model"]["gpu_fallback"] is True


def test_pretrained_without_a_weights_file_is_a_coded_error(tmp_path: Path) -> None:
    spec = make_spec(tmp_path, model_id="resnet18", params={"pretrained": True})

    with pytest.raises(TrainError) as caught:
        run_image_training(spec, lambda *_: None, lambda _: None)

    assert caught.value.code == "training.pretrained_missing"


def test_the_image_run_works_in_its_own_process(tmp_path: Path) -> None:
    spec = make_spec(tmp_path, params={"epochs": 5})
    fractions: list[float] = []
    log: list[str] = []

    result = run_in_process(
        spec,
        lambda: False,
        lambda fraction, _stage: fractions.append(fraction),
        log.append,
        module="mltp.vision.child",
    )

    assert result["metrics"]["accuracy"] >= 0.8
    assert fractions == sorted(fractions) and fractions[-1] == 1.0
    assert any(line.startswith("epoch 1/5") for line in log)
    assert (Path(spec.out_dir) / "model.pt").is_file()


def test_a_failing_image_run_comes_back_as_a_coded_error(tmp_path: Path) -> None:
    spec = make_spec(tmp_path).model_copy(update={"manifest_path": str(tmp_path / "gone.parquet")})

    with pytest.raises(TrainError) as caught:
        run_in_process(
            spec, lambda: False, lambda *_: None, lambda _: None, module="mltp.vision.child"
        )

    assert caught.value.code == "training.failed"
    assert "gone.parquet" in caught.value.detail


def test_stopping_an_image_run_ends_its_process_at_once(tmp_path: Path) -> None:
    spec = make_spec(tmp_path, params={"epochs": 100, "img_size": 128})
    seen = {"epoch_at": 0.0}

    def stop() -> bool:
        return seen["epoch_at"] > 0 and time.monotonic() - seen["epoch_at"] > 0.5

    def progress(_fraction: float, stage: str) -> None:
        if stage.startswith("epoch") and not seen["epoch_at"]:
            seen["epoch_at"] = time.monotonic()

    began = time.monotonic()
    with pytest.raises(RunCancelled):
        run_in_process(spec, stop, progress, lambda _: None, module="mltp.vision.child")

    assert time.monotonic() - began < 60
    assert not (Path(spec.out_dir) / "model.pt").exists()
    assert not (Path(spec.out_dir) / "result.json").exists()
