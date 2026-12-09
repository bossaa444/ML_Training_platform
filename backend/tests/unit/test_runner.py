import json
import time
from pathlib import Path

import pytest
from training_data import make_spec

from mltp.training.catalog import CLASSIFICATION
from mltp.training.errors import TrainError
from mltp.training.runner import RunCancelled, run_in_process


def test_a_run_in_its_own_process_reports_progress_and_returns_the_result(tmp_path: Path) -> None:
    spec = make_spec(tmp_path, "random_forest", CLASSIFICATION)
    stages: list[str] = []
    fractions: list[float] = []
    log: list[str] = []

    result = run_in_process(
        spec,
        lambda: False,
        lambda fraction, stage: (fractions.append(fraction), stages.append(stage)),
        log.append,
    )

    assert result["metrics"]["accuracy"] > 0.5
    assert fractions == sorted(fractions)
    assert fractions[-1] == 1.0
    assert [s for i, s in enumerate(stages) if i == 0 or s != stages[i - 1]] == [
        "load",
        "split",
        "fit",
        "evaluate",
        "save",
    ]
    assert any("training random_forest" in line for line in log)
    saved = json.loads((Path(spec.out_dir) / "result.json").read_text(encoding="utf-8"))
    assert saved["metrics"] == result["metrics"]


def test_a_run_that_cannot_work_comes_back_as_a_coded_error(tmp_path: Path) -> None:
    spec = make_spec(tmp_path, "random_forest", CLASSIFICATION, target="constant")

    with pytest.raises(TrainError) as caught:
        run_in_process(spec, lambda: False, lambda *_: None, lambda _: None)

    assert caught.value.code == "training.target_single_class"
    assert not (Path(spec.out_dir) / "model.joblib").exists()


def test_a_crash_inside_the_run_is_reported_with_its_cause(tmp_path: Path) -> None:
    spec = make_spec(tmp_path, "random_forest", CLASSIFICATION)
    broken = spec.model_copy(update={"parquet_path": str(tmp_path / "missing.parquet")})

    with pytest.raises(TrainError) as caught:
        run_in_process(broken, lambda: False, lambda *_: None, lambda _: None)

    assert caught.value.code == "training.failed"
    assert "missing.parquet" in caught.value.detail


def test_stopping_a_run_ends_its_process_at_once_and_leaves_no_model(tmp_path: Path) -> None:
    table = tmp_path / "big.parquet"
    from training_data import make_table

    make_table(table, 40_000)
    # this would take minutes: 2000 boosting rounds on 40,000 rows with scikit-learn
    spec = make_spec(
        tmp_path,
        "gradient_boosting",
        CLASSIFICATION,
        parquet=table,
        params={"n_estimators": 500, "max_depth": 6},
    )
    started_fitting = {"at": 0.0}

    def stop() -> bool:
        return started_fitting["at"] > 0 and time.monotonic() - started_fitting["at"] > 1.0

    def progress(_fraction: float, stage: str) -> None:
        if stage == "fit" and not started_fitting["at"]:
            started_fitting["at"] = time.monotonic()

    began = time.monotonic()
    with pytest.raises(RunCancelled):
        run_in_process(spec, stop, progress, lambda _: None)

    assert time.monotonic() - began < 30
    assert not (Path(spec.out_dir) / "model.joblib").exists()
    assert not (Path(spec.out_dir) / "result.json").exists()
