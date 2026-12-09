import json
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from training_data import SMALL, make_spec, make_table, quiet, read_frame

from mltp.training.bundle import ModelBundle, file_sha256, load_bundle
from mltp.training.catalog import CATALOG, CLASSIFICATION, REGRESSION
from mltp.training.data import load_training_frame, sample_fraction
from mltp.training.errors import ModelIntegrityError, TrainError
from mltp.training.train import run_training

CLASSIFIERS = sorted(m for m, d in CATALOG.items() if CLASSIFICATION in d.tasks)
REGRESSORS = sorted(m for m, d in CATALOG.items() if REGRESSION in d.tasks)


# ---- every model trains -----------------------------------------------------------------------


@pytest.mark.parametrize("model", CLASSIFIERS)
def test_every_classifier_trains_and_scores_well_above_chance(tmp_path: Path, model: str) -> None:
    spec = make_spec(tmp_path, model, CLASSIFICATION)

    result = run_training(spec, quiet)

    metrics = result["metrics"]
    assert 0.0 <= metrics["accuracy"] <= 1.0
    assert metrics["accuracy"] > 0.5, f"{model} barely beats guessing: {metrics['accuracy']}"
    assert 0.0 <= metrics["f1_macro"] <= 1.0
    assert result["report"]["confusion_matrix"]["labels"] == ["high", "low", "mid"]
    assert (
        sum(map(sum, result["report"]["confusion_matrix"]["matrix"])) == result["data"]["rows_test"]
    )
    assert (Path(spec.out_dir) / "model.joblib").is_file()
    assert result["model"]["id"] == model


@pytest.mark.parametrize("model", REGRESSORS)
def test_every_regressor_trains_and_fits_a_straight_line_target(tmp_path: Path, model: str) -> None:
    spec = make_spec(tmp_path, model, REGRESSION)

    result = run_training(spec, quiet)

    metrics = result["metrics"]
    assert metrics["rmse"] >= 0 and metrics["mae"] >= 0
    # distance-based and small neural models are thrown off by the columns that carry no signal
    floor = 0.3 if model in ("knn", "svm", "neural_network", "adaboost") else 0.5
    assert metrics["r2"] > floor, f"{model} explains too little: {metrics['r2']}"
    assert len(result["report"]["residuals"]["actual"]) <= 2000


# ---- the numbers are right --------------------------------------------------------------------


def test_the_scores_match_a_hand_calculation_on_the_saved_model(tmp_path: Path) -> None:
    spec = make_spec(tmp_path, "random_forest", CLASSIFICATION)
    result = run_training(spec, quiet)
    bundle = load_bundle(Path(spec.out_dir) / "model.joblib", result["model"]["sha256"])

    table = read_frame(spec.parquet_path)
    rows = table.dropna(subset=["label"])
    predicted = bundle.predict(rows)
    on_everything = sum(p == a for p, a in zip(predicted, rows["label"], strict=True)) / len(rows)

    # the saved model works on whole tables, and on rows it trained on it does better than chance
    assert on_everything > 0.5
    matrix = result["report"]["confusion_matrix"]["matrix"]
    correct = sum(matrix[i][i] for i in range(len(matrix)))
    assert result["metrics"]["accuracy"] == pytest.approx(correct / result["data"]["rows_test"])


def test_regression_scores_follow_their_definitions(tmp_path: Path) -> None:
    spec = make_spec(tmp_path, "linear_regression", REGRESSION)
    result = run_training(spec, quiet)

    residuals = result["report"]["residuals"]
    errors = [a - p for a, p in zip(residuals["actual"], residuals["predicted"], strict=True)]
    assert result["data"]["rows_test"] <= 2000  # every test row is in the residual sample
    rmse = (sum(e * e for e in errors) / len(errors)) ** 0.5
    mae = sum(abs(e) for e in errors) / len(errors)
    assert result["metrics"]["rmse"] == pytest.approx(rmse)
    assert result["metrics"]["mae"] == pytest.approx(mae)
    assert result["metrics"]["r2"] > 0.95  # the target is a straight line of x1 plus small terms


def test_the_roc_of_a_two_class_problem_is_a_valid_curve(tmp_path: Path) -> None:
    spec = make_spec(tmp_path, "logistic_regression", CLASSIFICATION, target="flag")

    result = run_training(spec, quiet)

    curve = result["report"]["roc"]["curves"][0]
    assert curve["fpr"][0] == 0 and curve["tpr"][0] == 0
    assert curve["fpr"][-1] == 1 and curve["tpr"][-1] == 1
    assert curve["fpr"] == sorted(curve["fpr"])
    assert 0.9 < result["metrics"]["roc_auc"] <= 1.0
    assert curve["auc"] == pytest.approx(result["metrics"]["roc_auc"])


def test_a_many_class_problem_gets_one_curve_per_class(tmp_path: Path) -> None:
    spec = make_spec(tmp_path, "random_forest", CLASSIFICATION)

    result = run_training(spec, quiet)

    assert {c["label"] for c in result["report"]["roc"]["curves"]} == {"high", "low", "mid"}
    assert 0.5 < result["metrics"]["roc_auc"] <= 1.0
    assert result["metrics"]["log_loss"] > 0


def test_importance_points_at_the_columns_that_drive_the_target(tmp_path: Path) -> None:
    for model in ("random_forest", "knn"):  # one that knows its own, one that is asked
        spec = make_spec(tmp_path, model, REGRESSION, name=model)

        result = run_training(spec, quiet)

        items = result["report"]["importance"]["items"]
        assert items[0]["feature"] == "x1"
        assert sum(i["importance"] for i in items) == pytest.approx(1.0)
        assert result["report"]["importance"]["method"] == (
            "model" if model == "random_forest" else "permutation"
        )


def test_importance_is_given_per_column_even_when_text_is_spread_over_many_numbers(
    tmp_path: Path,
) -> None:
    spec = make_spec(tmp_path, "random_forest", REGRESSION)

    items = run_training(spec, quiet)["report"]["importance"]["items"]

    names = [i["feature"] for i in items]
    assert "color" in names and "seen" in names  # not color_red, color_green, seen_hour...
    assert not any("\x00" in n for n in names)


# ---- the same seed gives the same run ---------------------------------------------------------


@pytest.mark.parametrize(
    "model", ["random_forest", "xgboost", "lightgbm", "catboost", "neural_network"]
)
def test_the_same_seed_gives_the_same_result(tmp_path: Path, model: str) -> None:
    first = run_training(make_spec(tmp_path, model, CLASSIFICATION, name="a"), quiet)
    second = run_training(make_spec(tmp_path, model, CLASSIFICATION, name="b"), quiet)

    assert first["metrics"] == second["metrics"]
    assert first["report"]["confusion_matrix"] == second["report"]["confusion_matrix"]
    assert first["data"]["rows_train"] == second["data"]["rows_train"]


def test_a_different_seed_makes_a_different_split(tmp_path: Path) -> None:
    one = run_training(make_spec(tmp_path, "random_forest", REGRESSION, seed=1, name="a"), quiet)
    two = run_training(make_spec(tmp_path, "random_forest", REGRESSION, seed=2, name="b"), quiet)

    assert one["metrics"]["rmse"] != two["metrics"]["rmse"]


# ---- the data that goes in --------------------------------------------------------------------


def test_useless_columns_are_left_out_and_the_reason_is_recorded(tmp_path: Path) -> None:
    spec = make_spec(tmp_path, "random_forest", CLASSIFICATION)

    result = run_training(spec, quiet)

    dropped = {d["name"]: d["reason"] for d in result["data"]["features_dropped"]}
    assert dropped["constant"] == "constant"
    assert dropped["code"] == "id_like"
    assert set(result["data"]["features_used"]) == {"id", "x1", "x2", "color", "site", "seen"}


def test_gaps_in_numbers_and_text_do_not_stop_a_model_that_cannot_take_them(tmp_path: Path) -> None:
    # logistic regression refuses missing values on its own; the pipeline fills them first
    spec = make_spec(tmp_path, "logistic_regression", CLASSIFICATION)

    result = run_training(spec, quiet)

    assert result["metrics"]["accuracy"] > 0.5


def test_rows_without_a_target_are_dropped_and_counted(tmp_path: Path) -> None:
    import duckdb

    table = tmp_path / "gaps.parquet"
    make_table(table, 400)
    gaps = tmp_path / "gaps2.parquet"
    con = duckdb.connect()
    con.execute(
        f"COPY (SELECT * REPLACE (CASE WHEN id % 10 = 0 THEN NULL ELSE label END AS label) "
        f"FROM read_parquet('{table.as_posix()}')) TO '{gaps.as_posix()}' (FORMAT parquet)"
    )
    con.close()

    result = run_training(make_spec(tmp_path, "random_forest", CLASSIFICATION, parquet=gaps), quiet)

    assert result["data"]["rows_without_target"] == 40
    assert result["data"]["rows_used"] == 360


BIG_ROWS = 30_000
# 30,000 rows of this table plan for about 63 MB; this budget forces a sample, which the floor of
# 10,000 rows keeps from shrinking further
TIGHT_BUDGET = 3_000_000


def test_the_width_of_the_prepared_table_counts_dates_and_text_values() -> None:
    from mltp.training.data import feature_width

    roles = {"n": "numeric", "when": "datetime", "kind": "categorical", "name": "categorical"}

    assert feature_width(roles, {"kind": 3, "name": 900}) == 1 + 5 + 3 + 30
    assert feature_width(roles, {}) == 1 + 5 + 30 + 30  # unknown: assume the most
    assert feature_width({"only": "categorical"}, {"only": 0}) == 1


def test_a_table_too_big_for_the_budget_is_sampled_in_proportion(tmp_path: Path) -> None:
    table = tmp_path / "big.parquet"
    make_table(table, BIG_ROWS)
    spec = make_spec(tmp_path, "random_forest", CLASSIFICATION, parquet=table, budget=TIGHT_BUDGET)

    full = load_training_frame(
        make_spec(tmp_path, "random_forest", CLASSIFICATION, parquet=table, name="f")
    )
    sampled = load_training_frame(spec)

    assert full.info["sampled"] is False
    assert sampled.info["sampled"] is True
    assert sampled.info["sample_method"] == "stratified"
    assert sampled.info["rows_used"] < full.info["rows_used"]
    share = sampled.info["rows_used"] / full.info["rows_used"]
    assert sampled.info["sample_fraction"] == pytest.approx(share, abs=0.01)
    # every class keeps its share of the rows
    before = full.target.value_counts(normalize=True)
    after = sampled.target.value_counts(normalize=True)
    for label in before.index:
        assert after[label] == pytest.approx(before[label], abs=0.02)


def test_the_same_seed_picks_the_same_sample(tmp_path: Path) -> None:
    table = tmp_path / "big.parquet"
    make_table(table, BIG_ROWS)

    def rows(seed: int, name: str) -> list[int]:
        spec = make_spec(
            tmp_path,
            "random_forest",
            CLASSIFICATION,
            parquet=table,
            budget=TIGHT_BUDGET,
            seed=seed,
            name=name,
        )
        return list(load_training_frame(spec).frame["id"])

    assert rows(5, "a") == rows(5, "b")
    assert rows(5, "a") != rows(6, "c")


def test_the_sample_is_recorded_so_the_user_can_be_told(tmp_path: Path) -> None:
    table = tmp_path / "big.parquet"
    make_table(table, BIG_ROWS)
    spec = make_spec(tmp_path, "random_forest", CLASSIFICATION, parquet=table, budget=TIGHT_BUDGET)
    messages: list[str] = []

    result = run_training(spec, lambda _f, _s, text: messages.append(text) if text else None)

    assert result["data"]["sampled"] is True
    assert any("training on" in m for m in messages)
    assert json.loads((Path(spec.out_dir) / "result.json").read_text())["data"]["sampled"] is True


def test_small_budgets_do_not_shrink_a_table_below_a_useful_size() -> None:
    assert sample_fraction(1_000_000, 10, 1024**3) is None
    assert sample_fraction(1_000_000, 10, 1024**2) is not None
    assert (sample_fraction(1_000_000, 10, 1024) or 0) * 1_000_000 >= 10_000
    assert sample_fraction(50, 10, 1) is None  # already below the floor


# ---- things that must be refused --------------------------------------------------------------


@pytest.mark.parametrize(
    ("target", "task", "features", "code"),
    [
        ("constant", CLASSIFICATION, None, "training.target_single_class"),
        ("code", REGRESSION, None, "training.target_not_numeric"),
        ("y", CLASSIFICATION, ["code"], "training.too_many_classes"),
    ],
)
def test_impossible_requests_fail_with_a_code_not_a_traceback(
    tmp_path: Path, target: str, task: str, features: list[str] | None, code: str
) -> None:
    spec = make_spec(tmp_path, "random_forest", task, target=target, features=features)

    with pytest.raises(TrainError) as caught:
        run_training(spec, quiet)

    assert caught.value.code == code


def test_a_table_with_too_few_rows_is_refused(tmp_path: Path) -> None:
    table = tmp_path / "tiny.parquet"
    make_table(table, 8)

    with pytest.raises(TrainError) as caught:
        run_training(make_spec(tmp_path, "random_forest", CLASSIFICATION, parquet=table), quiet)

    assert caught.value.code == "training.too_few_rows"


def test_features_that_cannot_be_used_leave_nothing_to_train_on(tmp_path: Path) -> None:
    spec = make_spec(tmp_path, "random_forest", CLASSIFICATION, features=["constant"])

    with pytest.raises(TrainError) as caught:
        run_training(spec, quiet)

    assert caught.value.code == "training.no_features"


# ---- the GPU ----------------------------------------------------------------------------------


def test_a_model_runs_on_the_cpu_when_there_is_no_gpu(tmp_path: Path) -> None:
    result = run_training(make_spec(tmp_path, "xgboost", CLASSIFICATION, device="cpu"), quiet)

    assert result["model"]["device"] == "cpu"
    assert result["model"]["gpu_fallback"] is False


def test_a_gpu_that_fails_hands_the_job_to_the_cpu(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import mltp.training.catalog as catalog

    real = catalog.CATALOG["xgboost"].build
    asked: list[str] = []

    def build(task: str, params: dict[str, Any], seed: int, n_jobs: int, device: str) -> Any:
        asked.append(device)
        if device == "cuda":
            raise RuntimeError("CUDA error: no kernel image is available")
        return real(task, params, seed, n_jobs, device)

    monkeypatch.setitem(
        catalog.CATALOG, "xgboost", replace(catalog.CATALOG["xgboost"], build=build)
    )
    messages: list[str] = []

    result = run_training(
        make_spec(tmp_path, "xgboost", CLASSIFICATION, device="cuda"),
        lambda _f, _s, text: messages.append(text) if text else None,
    )

    assert asked == ["cuda", "cpu"]
    assert result["model"]["device"] == "cpu"
    assert result["model"]["gpu_fallback"] is True
    assert any("retrying on CPU" in m for m in messages)
    assert result["metrics"]["accuracy"] > 0.5


# ---- saved models -----------------------------------------------------------------------------


def test_a_saved_model_loads_and_predicts_labels_and_probabilities(tmp_path: Path) -> None:
    spec = make_spec(tmp_path, "random_forest", CLASSIFICATION)
    result = run_training(spec, quiet)

    bundle = load_bundle(Path(spec.out_dir) / "model.joblib", result["model"]["sha256"])

    table = read_frame(spec.parquet_path).head(5)
    assert isinstance(bundle, ModelBundle)
    assert set(bundle.predict(table)) <= {"high", "low", "mid"}
    probabilities = bundle.predict_proba(table)
    assert probabilities.shape == (5, 3)
    assert probabilities.sum(axis=1).tolist() == pytest.approx([1.0] * 5)


def test_a_model_given_a_table_without_one_of_its_columns_says_which(tmp_path: Path) -> None:
    spec = make_spec(tmp_path, "random_forest", CLASSIFICATION)
    result = run_training(spec, quiet)
    bundle = load_bundle(Path(spec.out_dir) / "model.joblib", result["model"]["sha256"])
    table = read_frame(spec.parquet_path).head(3).drop(columns=["x1", "color"])

    with pytest.raises(TrainError) as caught:
        bundle.predict(table)

    assert caught.value.code == "training.missing_columns"
    assert set(caught.value.params["columns"]) == {"x1", "color"}


def test_a_model_copes_with_a_new_text_value_and_a_missing_number(tmp_path: Path) -> None:
    spec = make_spec(tmp_path, "random_forest", REGRESSION)
    result = run_training(spec, quiet)
    bundle = load_bundle(Path(spec.out_dir) / "model.joblib", result["model"]["sha256"])
    table = read_frame(spec.parquet_path).head(4)
    table["color"] = "purple"
    table["x1"] = None

    assert len(bundle.predict(table)) == 4


def test_a_model_file_that_was_changed_is_refused_before_it_is_read(tmp_path: Path) -> None:
    spec = make_spec(tmp_path, "random_forest", CLASSIFICATION)
    result = run_training(spec, quiet)
    path = Path(spec.out_dir) / "model.joblib"
    fingerprint = result["model"]["sha256"]
    assert file_sha256(path) == fingerprint

    with path.open("ab") as handle:
        handle.write(b"\x00tampered")

    with pytest.raises(ModelIntegrityError):
        load_bundle(path, fingerprint)


def test_a_swapped_or_missing_model_file_is_refused(tmp_path: Path) -> None:
    spec = make_spec(tmp_path, "random_forest", CLASSIFICATION)
    result = run_training(spec, quiet)
    path = Path(spec.out_dir) / "model.joblib"
    fingerprint = result["model"]["sha256"]

    other = tmp_path / "other.joblib"
    other.write_bytes(b"not a model at all")
    with pytest.raises(ModelIntegrityError):
        load_bundle(other, fingerprint)
    with pytest.raises(ModelIntegrityError):
        load_bundle(path, "0" * 64)
    path.unlink()
    with pytest.raises(ModelIntegrityError):
        load_bundle(path, fingerprint)


def test_a_pickle_that_would_run_code_is_never_opened(tmp_path: Path) -> None:
    import pickle

    class Evil:
        def __reduce__(self) -> tuple[Any, ...]:
            return (open, (str(tmp_path / "pwned"), "w"))

    path = tmp_path / "evil.joblib"
    path.write_bytes(pickle.dumps(Evil()))

    with pytest.raises(ModelIntegrityError):
        load_bundle(path, "f" * 64)

    assert not (tmp_path / "pwned").exists()


def test_small_models_are_listed_for_every_quick_setting() -> None:
    """The settings used to keep these tests fast must themselves be valid."""
    for model_id, params in SMALL.items():
        from mltp.training.catalog import resolve_params

        task = CLASSIFICATION
        assert resolve_params(model_id, task, params)
