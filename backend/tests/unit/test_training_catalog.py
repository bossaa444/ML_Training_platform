from pathlib import Path

import pytest

from mltp.training.catalog import (
    CATALOG,
    CLASSIFICATION,
    REGRESSION,
    defaults_for,
    describe_catalog,
    load_overrides,
    load_run_defaults,
    model_def,
    resolve_params,
)
from mltp.training.errors import TrainError
from mltp.training.gpu import choose_device, parse_smi
from mltp.training.recommend import (
    data_size_label,
    get_model_recommendation,
    guess_task,
)

CONFIG = Path(__file__).resolve().parents[3] / "config" / "models.yaml"


def test_every_model_does_at_least_one_kind_of_problem() -> None:
    assert len(CATALOG) >= 17
    for model in CATALOG.values():
        assert model.tasks
        assert set(model.tasks) <= {CLASSIFICATION, REGRESSION}
        assert 1 <= model.complexity <= 4


def test_the_four_boosting_libraries_and_the_mlp_are_present() -> None:
    for model_id in ("xgboost", "lightgbm", "catboost", "gradient_boosting", "neural_network"):
        assert set(CATALOG[model_id].tasks) == {CLASSIFICATION, REGRESSION}


def test_asking_for_a_model_that_cannot_do_the_task_is_refused() -> None:
    with pytest.raises(TrainError) as wrong_task:
        model_def("logistic_regression", REGRESSION)
    assert wrong_task.value.code == "training.model_not_for_task"

    with pytest.raises(TrainError) as unknown:
        model_def("deep_magic", CLASSIFICATION)
    assert unknown.value.code == "training.unknown_model"


# ---- parameters -------------------------------------------------------------------------------


def test_defaults_fill_in_what_the_user_did_not_choose() -> None:
    params = resolve_params("random_forest", CLASSIFICATION, {"n_estimators": 50})

    assert params == {
        "n_estimators": 50,
        "max_depth": 20,
        "min_samples_split": 2,
        "min_samples_leaf": 1,
    }


@pytest.mark.parametrize(
    ("given", "code"),
    [
        ({"nope": 1}, "training.unknown_param"),
        ({"n_estimators": 5}, "training.param_out_of_range"),
        ({"n_estimators": 100000}, "training.param_out_of_range"),
        ({"n_estimators": "many"}, "training.param_invalid"),
        ({"n_estimators": 10.5}, "training.param_invalid"),
        ({"n_estimators": True}, "training.param_invalid"),
        ({"max_depth": None}, "training.param_invalid"),
    ],
)
def test_a_parameter_that_is_unknown_or_out_of_range_is_refused(
    given: dict[str, object], code: str
) -> None:
    with pytest.raises(TrainError) as caught:
        resolve_params("random_forest", CLASSIFICATION, given)

    assert caught.value.code == code


def test_choices_and_lists_are_checked() -> None:
    assert resolve_params("svm", CLASSIFICATION, {"kernel": "linear"})["kernel"] == "linear"
    with pytest.raises(TrainError):
        resolve_params("svm", CLASSIFICATION, {"kernel": "__import__('os')"})

    layers = resolve_params("neural_network", REGRESSION, {"hidden_layers": [32, 16]})
    assert layers["hidden_layers"] == [32, 16]
    for bad in ([], [1], [32] * 6, ["a"], "32", [True]):
        with pytest.raises(TrainError):
            resolve_params("neural_network", REGRESSION, {"hidden_layers": bad})


def test_a_trees_split_rule_depends_on_the_task() -> None:
    assert resolve_params("decision_tree", CLASSIFICATION, None)["criterion"] == "gini"
    assert resolve_params("decision_tree", REGRESSION, None)["criterion"] == "squared_error"
    with pytest.raises(TrainError):
        resolve_params("decision_tree", REGRESSION, {"criterion": "gini"})


def test_a_boosted_tree_starts_shallower_in_scikit_learn_than_in_xgboost() -> None:
    assert resolve_params("gradient_boosting", CLASSIFICATION, None)["max_depth"] == 3
    assert resolve_params("xgboost", CLASSIFICATION, None)["max_depth"] == 6


# ---- config/models.yaml -----------------------------------------------------------------------


def test_the_shipped_config_gives_defaults() -> None:
    overrides = load_overrides(CONFIG)
    assert "classification" in overrides
    assert overrides["classification"]["random_forest"]["n_estimators"] == 100

    forest = defaults_for(model_def("random_forest", CLASSIFICATION), CLASSIFICATION, overrides)
    assert forest["n_estimators"] == 100
    assert load_run_defaults(CONFIG) == {"test_size": 0.2, "seed": 42}


def test_the_config_can_change_a_default(tmp_path: Path) -> None:
    path = tmp_path / "models.yaml"
    path.write_text(
        "tabular:\n  default:\n    test_size: 0.3\n    random_state: 5\n"
        "  classification:\n    random_forest:\n      n_estimators: 250\n",
        encoding="utf-8",
    )

    params = resolve_params("random_forest", CLASSIFICATION, None, load_overrides(path))

    assert params["n_estimators"] == 250
    assert load_run_defaults(path) == {"test_size": 0.3, "seed": 5}


def test_a_config_value_that_is_not_allowed_is_ignored_not_trusted(tmp_path: Path) -> None:
    path = tmp_path / "models.yaml"
    path.write_text(
        "tabular:\n  classification:\n    random_forest:\n"
        "      n_estimators: 99999\n      shell: rm -rf\n      max_depth: 12\n",
        encoding="utf-8",
    )

    params = resolve_params("random_forest", CLASSIFICATION, None, load_overrides(path))

    assert params["n_estimators"] == 100  # out of range: the code's default stays
    assert params["max_depth"] == 12
    assert "shell" not in params


@pytest.mark.parametrize("content", ["", ":::not yaml:::\n\t-", "tabular: 5", "- a\n- b"])
def test_a_missing_or_broken_config_means_no_overrides(tmp_path: Path, content: str) -> None:
    path = tmp_path / "models.yaml"
    path.write_text(content, encoding="utf-8")

    assert load_overrides(path) == {}
    assert load_overrides(tmp_path / "absent.yaml") == {}
    assert load_run_defaults(tmp_path / "absent.yaml") == {"test_size": 0.2, "seed": 42}
    assert resolve_params("ridge", REGRESSION, None, {})["alpha"] == 1.0


def test_the_keras_style_settings_in_the_config_do_not_break_the_mlp() -> None:
    overrides = load_overrides(CONFIG)

    params = resolve_params("neural_network", CLASSIFICATION, None, overrides)

    assert params["hidden_layers"] == [128, 64]
    assert params["epochs"] == 100
    assert "dropout" not in params


def test_the_catalog_description_lists_parameters_and_defaults() -> None:
    models = {m["id"]: m for m in describe_catalog(CLASSIFICATION, load_overrides(CONFIG))}

    assert "linear_regression" not in models
    forest = models["random_forest"]
    assert [p["name"] for p in forest["params"]["classification"]][0] == "n_estimators"
    assert forest["defaults"]["classification"]["max_depth"] == 20
    assert models["xgboost"]["gpu"] is True
    assert models["lightgbm"]["gpu"] is False


# ---- recommendations --------------------------------------------------------------------------


def test_recommendations_follow_the_size_of_the_table() -> None:
    small = get_model_recommendation(500, False, "balanced", "intermediate", CLASSIFICATION)
    medium = get_model_recommendation(5_000, False, "balanced", "intermediate", CLASSIFICATION)
    large = get_model_recommendation(500_000, False, "balanced", "intermediate", CLASSIFICATION)

    assert small[0] == "random_forest"
    assert medium[:2] == ["random_forest", "xgboost"]
    assert large[0] == "lightgbm"
    assert (data_size_label(500), data_size_label(5_000), data_size_label(50_000)) == (
        "small",
        "medium",
        "large",
    )


def test_text_columns_put_catboost_first_and_the_goal_moves_favourites_up() -> None:
    assert get_model_recommendation(5_000, True, "balanced", "expert", CLASSIFICATION)[0] == (
        "catboost"
    )
    assert get_model_recommendation(5_000, False, "accuracy", "expert", CLASSIFICATION)[0] == (
        "xgboost"
    )
    assert get_model_recommendation(5_000, False, "speed", "expert", CLASSIFICATION)[0] == (
        "lightgbm"
    )
    assert get_model_recommendation(5_000, False, "interpretability", "expert", CLASSIFICATION)[
        0
    ] == ("decision_tree")


def test_a_beginner_is_kept_to_simple_models_and_a_regression_gets_regression_models() -> None:
    beginner = get_model_recommendation(50_000, True, "accuracy", "beginner", CLASSIFICATION)
    assert set(beginner) <= {"random_forest", "logistic_regression", "decision_tree"}
    assert beginner

    regression = get_model_recommendation(500, False, "interpretability", "beginner", REGRESSION)
    assert "logistic_regression" not in regression
    assert "linear_regression" in regression
    for model_id in regression:
        assert REGRESSION in CATALOG[model_id].tasks


@pytest.mark.parametrize("task", [CLASSIFICATION, REGRESSION])
@pytest.mark.parametrize("skill", ["beginner", "intermediate", "expert"])
@pytest.mark.parametrize("goal", ["balanced", "accuracy", "speed", "interpretability"])
@pytest.mark.parametrize("rows", [10, 5_000, 5_000_000])
def test_every_recommendation_is_a_real_model_that_can_do_the_task(
    rows: int, goal: str, skill: str, task: str
) -> None:
    models = get_model_recommendation(rows, rows > 100, goal, skill, task)  # type: ignore[arg-type]

    assert 1 <= len(models) <= 5
    assert len(set(models)) == len(models)
    for model_id in models:
        assert task in CATALOG[model_id].tasks


@pytest.mark.parametrize(
    ("kind", "type_name", "distinct", "rows", "task"),
    [
        ("text", "VARCHAR", 3, 1000, CLASSIFICATION),
        ("boolean", "BOOLEAN", 2, 1000, CLASSIFICATION),
        ("numeric", "BIGINT", 2, 1000, CLASSIFICATION),
        ("numeric", "BIGINT", 5, 1000, CLASSIFICATION),
        ("numeric", "BIGINT", 500, 1000, REGRESSION),
        ("numeric", "DOUBLE", 5, 1000, REGRESSION),
        ("numeric", "DOUBLE", 1000, 1000, REGRESSION),
        ("numeric", "INTEGER", 30, 100_000, REGRESSION),
        ("temporal", "TIMESTAMP", 100, 1000, REGRESSION),
    ],
)
def test_the_kind_of_problem_is_guessed_from_the_target(
    kind: str, type_name: str, distinct: int, rows: int, task: str
) -> None:
    assert guess_task(kind, type_name, distinct, rows)[0] == task


# ---- GPU --------------------------------------------------------------------------------------


def test_the_driver_output_is_read_and_junk_is_skipped() -> None:
    text = "NVIDIA RTX A4000, 16376, 551.23\n\nbad line\n, 5, 6\nGPU B, notanumber, 1\n"

    assert parse_smi(text) == [{"name": "NVIDIA RTX A4000", "memory_mb": 16376, "driver": "551.23"}]
    assert parse_smi("") == []


def test_a_gpu_is_used_only_when_there_is_one_and_the_model_can_and_it_is_allowed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("mltp.training.gpu.detect_gpus", lambda: ({"name": "x"},))

    assert choose_device(True, True, "auto") == "cuda"
    assert choose_device(False, True, "auto") == "cpu"  # the user turned it off
    assert choose_device(True, False, "auto") == "cpu"  # LightGBM and scikit-learn have none
    assert choose_device(True, True, "off") == "cpu"  # the server turned it off

    monkeypatch.setattr("mltp.training.gpu.detect_gpus", lambda: ())
    assert choose_device(True, True, "auto") == "cpu"
