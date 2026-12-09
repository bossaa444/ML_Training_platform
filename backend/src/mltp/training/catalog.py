"""The models that can be trained, their parameters and how to build them.

Every model is a plain scikit-learn style estimator: scikit-learn's own, XGBoost, LightGBM and
CatBoost. The neural network is scikit-learn's MLP, which needs no deep learning framework.
Libraries are imported only when a model is built, so listing the catalog stays instant.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from mltp.training.errors import TrainError
from mltp.training.params import ParamSpec, check_value, validate_params

CLASSIFICATION = "classification"
REGRESSION = "regression"
TASKS = (CLASSIFICATION, REGRESSION)
BOTH = (CLASSIFICATION, REGRESSION)


def _int(name: str, default: int, lo: int, hi: int, task: str | None = None) -> ParamSpec:
    return ParamSpec(name, "int", default, lo, hi, task=task)


def _float(name: str, default: float, lo: float, hi: float) -> ParamSpec:
    return ParamSpec(name, "float", default, lo, hi)


def _choice(name: str, default: str, *choices: str) -> ParamSpec:
    return ParamSpec(name, "choice", default, choices=choices)


# ---- parameter groups shared by several models ----------------------------------------------

FOREST = [
    _int("n_estimators", 100, 10, 500),
    _int("max_depth", 20, 3, 50),
    _int("min_samples_split", 2, 2, 20),
    _int("min_samples_leaf", 1, 1, 10),
]
BOOSTING = [
    _int("n_estimators", 100, 10, 500),
    _float("learning_rate", 0.1, 0.001, 0.3),
    _int("max_depth", 6, 3, 15),
]
ALPHA = [_float("alpha", 1.0, 0.01, 10.0)]


@dataclass(frozen=True)
class ModelDef:
    id: str
    tasks: tuple[str, ...]
    complexity: int  # 1 easy ... 4 very hard
    params: list[ParamSpec]
    build: Callable[[str, dict[str, Any], int, int, str], Any]
    scaled: bool = False  # whether the model wants standardised numbers
    gpu: bool = False
    note: str = ""
    # defaults that differ from the ParamSpec default for one task
    task_defaults: dict[str, dict[str, Any]] = field(default_factory=dict)

    def specs(self, task: str) -> list[ParamSpec]:
        return [p for p in self.params if p.task in (None, task)]


# ---- builders -------------------------------------------------------------------------------
# Each takes (task, params, seed, n_jobs, device) and returns an unfitted estimator.


def _is_clf(task: str) -> bool:
    return task == CLASSIFICATION


def _logistic(task: str, p: dict[str, Any], seed: int, n_jobs: int, device: str) -> Any:
    from sklearn.linear_model import LogisticRegression

    return LogisticRegression(
        C=p["C"], solver=p["solver"], max_iter=p["max_iter"], random_state=seed
    )


def _linear(task: str, p: dict[str, Any], seed: int, n_jobs: int, device: str) -> Any:
    from sklearn.linear_model import LinearRegression

    return LinearRegression()


def _ridge(task: str, p: dict[str, Any], seed: int, n_jobs: int, device: str) -> Any:
    from sklearn.linear_model import Ridge

    return Ridge(alpha=p["alpha"], random_state=seed)


def _lasso(task: str, p: dict[str, Any], seed: int, n_jobs: int, device: str) -> Any:
    from sklearn.linear_model import Lasso

    return Lasso(alpha=p["alpha"], random_state=seed, max_iter=5000)


def _elastic(task: str, p: dict[str, Any], seed: int, n_jobs: int, device: str) -> Any:
    from sklearn.linear_model import ElasticNet

    return ElasticNet(alpha=p["alpha"], l1_ratio=p["l1_ratio"], random_state=seed, max_iter=5000)


def _tree(task: str, p: dict[str, Any], seed: int, n_jobs: int, device: str) -> Any:
    from sklearn.tree import DecisionTreeClassifier, DecisionTreeRegressor

    cls = DecisionTreeClassifier if _is_clf(task) else DecisionTreeRegressor
    return cls(
        max_depth=p["max_depth"],
        min_samples_split=p["min_samples_split"],
        min_samples_leaf=p["min_samples_leaf"],
        criterion=p["criterion"],
        random_state=seed,
    )


def _forest(task: str, p: dict[str, Any], seed: int, n_jobs: int, device: str) -> Any:
    from sklearn.ensemble import RandomForestClassifier, RandomForestRegressor

    cls = RandomForestClassifier if _is_clf(task) else RandomForestRegressor
    return cls(**_forest_args(p), random_state=seed, n_jobs=n_jobs)


def _extra(task: str, p: dict[str, Any], seed: int, n_jobs: int, device: str) -> Any:
    from sklearn.ensemble import ExtraTreesClassifier, ExtraTreesRegressor

    cls = ExtraTreesClassifier if _is_clf(task) else ExtraTreesRegressor
    return cls(**_forest_args(p), random_state=seed, n_jobs=n_jobs)


def _forest_args(p: dict[str, Any]) -> dict[str, Any]:
    keys = ("n_estimators", "max_depth", "min_samples_split", "min_samples_leaf")
    return {k: p[k] for k in keys}


def _gradient_boosting(task: str, p: dict[str, Any], seed: int, n_jobs: int, device: str) -> Any:
    from sklearn.ensemble import GradientBoostingClassifier, GradientBoostingRegressor

    cls = GradientBoostingClassifier if _is_clf(task) else GradientBoostingRegressor
    return cls(
        n_estimators=p["n_estimators"],
        learning_rate=p["learning_rate"],
        max_depth=p["max_depth"],
        subsample=p["subsample"],
        random_state=seed,
    )


def _adaboost(task: str, p: dict[str, Any], seed: int, n_jobs: int, device: str) -> Any:
    from sklearn.ensemble import AdaBoostClassifier, AdaBoostRegressor

    cls = AdaBoostClassifier if _is_clf(task) else AdaBoostRegressor
    return cls(n_estimators=p["n_estimators"], learning_rate=p["learning_rate"], random_state=seed)


def _xgboost(task: str, p: dict[str, Any], seed: int, n_jobs: int, device: str) -> Any:
    import xgboost

    cls = xgboost.XGBClassifier if _is_clf(task) else xgboost.XGBRegressor
    return cls(
        n_estimators=p["n_estimators"],
        learning_rate=p["learning_rate"],
        max_depth=p["max_depth"],
        subsample=p["subsample"],
        tree_method="hist",
        device=device,
        random_state=seed,
        n_jobs=n_jobs,
        verbosity=0,
    )


def _lightgbm(task: str, p: dict[str, Any], seed: int, n_jobs: int, device: str) -> Any:
    import lightgbm

    cls = lightgbm.LGBMClassifier if _is_clf(task) else lightgbm.LGBMRegressor
    return cls(
        n_estimators=p["n_estimators"],
        learning_rate=p["learning_rate"],
        num_leaves=p["num_leaves"],
        max_depth=p["max_depth"],
        subsample=p["subsample"],
        subsample_freq=1 if p["subsample"] < 1 else 0,
        random_state=seed,
        n_jobs=n_jobs,
        verbose=-1,
        deterministic=True,
        force_row_wise=True,
    )


def _catboost(task: str, p: dict[str, Any], seed: int, n_jobs: int, device: str) -> Any:
    import catboost

    cls = catboost.CatBoostClassifier if _is_clf(task) else catboost.CatBoostRegressor
    return cls(
        iterations=p["iterations"],
        learning_rate=p["learning_rate"],
        depth=p["depth"],
        l2_leaf_reg=p["l2_leaf_reg"],
        random_seed=seed,
        thread_count=n_jobs,
        task_type="GPU" if device == "cuda" else "CPU",
        verbose=0,
        allow_writing_files=False,
    )


def _svm(task: str, p: dict[str, Any], seed: int, n_jobs: int, device: str) -> Any:
    from sklearn.svm import SVC, SVR

    args = {"C": p["C"], "kernel": p["kernel"], "gamma": p["gamma"]}
    return SVC(**args, random_state=seed) if _is_clf(task) else SVR(**args)


def _knn(task: str, p: dict[str, Any], seed: int, n_jobs: int, device: str) -> Any:
    from sklearn.neighbors import KNeighborsClassifier, KNeighborsRegressor

    cls = KNeighborsClassifier if _is_clf(task) else KNeighborsRegressor
    return cls(
        n_neighbors=p["n_neighbors"], weights=p["weights"], metric=p["metric"], n_jobs=n_jobs
    )


def _bayes(task: str, p: dict[str, Any], seed: int, n_jobs: int, device: str) -> Any:
    from sklearn.naive_bayes import GaussianNB

    return GaussianNB(var_smoothing=p["var_smoothing"])


def _mlp(task: str, p: dict[str, Any], seed: int, n_jobs: int, device: str) -> Any:
    from sklearn.neural_network import MLPClassifier, MLPRegressor

    cls = MLPClassifier if _is_clf(task) else MLPRegressor
    return cls(
        hidden_layer_sizes=tuple(p["hidden_layers"]),
        alpha=p["alpha"],
        learning_rate_init=p["learning_rate"],
        max_iter=p["epochs"],
        batch_size=p["batch_size"],
        early_stopping=True,
        n_iter_no_change=p["early_stopping_patience"],
        random_state=seed,
    )


CRITERION = ParamSpec(
    "criterion",
    "choice",
    "gini",
    choices_by_task={
        CLASSIFICATION: ("gini", "entropy"),
        REGRESSION: ("squared_error", "absolute_error"),
    },
)

_SUBSAMPLE = _float("subsample", 0.8, 0.5, 1.0)

CATALOG: dict[str, ModelDef] = {
    d.id: d
    for d in [
        ModelDef(
            "logistic_regression",
            (CLASSIFICATION,),
            1,
            [
                _float("C", 1.0, 0.01, 10.0),
                _choice("solver", "lbfgs", "lbfgs", "liblinear", "saga"),
                _int("max_iter", 1000, 100, 5000),
            ],
            _logistic,
            scaled=True,
        ),
        ModelDef("linear_regression", (REGRESSION,), 1, [], _linear, scaled=True),
        ModelDef("ridge", (REGRESSION,), 1, list(ALPHA), _ridge, scaled=True),
        ModelDef("lasso", (REGRESSION,), 1, list(ALPHA), _lasso, scaled=True),
        ModelDef(
            "elastic_net",
            (REGRESSION,),
            2,
            [*ALPHA, _float("l1_ratio", 0.5, 0.0, 1.0)],
            _elastic,
            scaled=True,
        ),
        ModelDef(
            "decision_tree",
            BOTH,
            1,
            [
                _int("max_depth", 20, 3, 50),
                _int("min_samples_split", 2, 2, 20),
                _int("min_samples_leaf", 1, 1, 10),
                CRITERION,
            ],
            _tree,
            task_defaults={REGRESSION: {"criterion": "squared_error"}},
        ),
        ModelDef("random_forest", BOTH, 2, list(FOREST), _forest),
        ModelDef("extra_trees", BOTH, 2, list(FOREST), _extra),
        ModelDef(
            "gradient_boosting",
            BOTH,
            3,
            [*BOOSTING, _float("subsample", 1.0, 0.5, 1.0)],
            _gradient_boosting,
            task_defaults={CLASSIFICATION: {"max_depth": 3}, REGRESSION: {"max_depth": 3}},
            note="slow on large tables; XGBoost or LightGBM do the same job faster",
        ),
        ModelDef(
            "adaboost",
            BOTH,
            2,
            [_int("n_estimators", 100, 10, 500), _float("learning_rate", 1.0, 0.01, 2.0)],
            _adaboost,
        ),
        ModelDef("xgboost", BOTH, 3, [*BOOSTING, _SUBSAMPLE], _xgboost, gpu=True),
        ModelDef(
            "lightgbm",
            BOTH,
            3,
            [
                _int("n_estimators", 100, 10, 500),
                _float("learning_rate", 0.1, 0.001, 0.3),
                _int("num_leaves", 31, 2, 256),
                _int("max_depth", -1, -1, 15),
                _SUBSAMPLE,
            ],
            _lightgbm,
        ),
        ModelDef(
            "catboost",
            BOTH,
            3,
            [
                _int("iterations", 100, 10, 500),
                _float("learning_rate", 0.1, 0.001, 0.3),
                _int("depth", 6, 3, 10),
                _int("l2_leaf_reg", 3, 1, 10),
            ],
            _catboost,
            gpu=True,
        ),
        ModelDef(
            "svm",
            BOTH,
            3,
            [
                _float("C", 1.0, 0.01, 10.0),
                _choice("kernel", "rbf", "rbf", "linear", "poly"),
                _choice("gamma", "scale", "scale", "auto"),
            ],
            _svm,
            scaled=True,
            note="gets slow beyond a few tens of thousands of rows",
        ),
        ModelDef(
            "knn",
            BOTH,
            1,
            [
                _int("n_neighbors", 5, 1, 50),
                _choice("weights", "uniform", "uniform", "distance"),
                _choice("metric", "euclidean", "euclidean", "manhattan", "minkowski"),
            ],
            _knn,
            scaled=True,
        ),
        ModelDef(
            "naive_bayes",
            (CLASSIFICATION,),
            1,
            [_float("var_smoothing", 1e-9, 1e-12, 1e-3)],
            _bayes,
        ),
        ModelDef(
            "neural_network",
            BOTH,
            4,
            [
                ParamSpec("hidden_layers", "int_list", [128, 64], 4, 512, min_items=1, max_items=5),
                _float("alpha", 1e-4, 1e-6, 1.0),
                _float("learning_rate", 0.001, 0.0001, 0.01),
                _int("epochs", 100, 10, 500),
                _int("batch_size", 32, 8, 1024),
                _int("early_stopping_patience", 10, 3, 50),
            ],
            _mlp,
            scaled=True,
        ),
    ]
}


def model_def(model_id: str, task: str) -> ModelDef:
    """The model, if it exists and can do ``task``."""
    found = CATALOG.get(model_id)
    if found is None:
        raise TrainError("training.unknown_model", {"model": model_id})
    if task not in found.tasks:
        raise TrainError("training.model_not_for_task", {"model": model_id, "task": task})
    return found


# ---- defaults from config/models.yaml --------------------------------------------------------


def load_overrides(path: Path | None) -> dict[str, dict[str, dict[str, Any]]]:
    """``{task: {model: {param: value}}}`` from the ``tabular`` section of the config file.

    A missing or unreadable file means no overrides; the defaults in this module apply.
    """
    if path is None or not path.is_file():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        return {}
    tabular = data.get("tabular") if isinstance(data, dict) else None
    if not isinstance(tabular, dict):
        return {}
    return {
        task: {k: v for k, v in tabular[task].items() if isinstance(v, dict)}
        for task in TASKS
        if isinstance(tabular.get(task), dict)
    }


def load_run_defaults(path: Path | None) -> dict[str, Any]:
    """``test_size`` and ``seed`` a new run starts with, from ``tabular.default`` in the config."""
    found: dict[str, Any] = {"test_size": 0.2, "seed": 42}
    if path is None or not path.is_file():
        return found
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        section = data["tabular"]["default"]
    except (OSError, yaml.YAMLError, KeyError, TypeError):
        return found
    size, seed = section.get("test_size"), section.get("random_state")
    if isinstance(size, float) and 0.05 <= size <= 0.5:
        found["test_size"] = size
    if isinstance(seed, int) and not isinstance(seed, bool) and 0 <= seed <= 2**31 - 1:
        found["seed"] = seed
    return found


def defaults_for(
    model: ModelDef, task: str, overrides: dict[str, dict[str, dict[str, Any]]] | None = None
) -> dict[str, Any]:
    """Default value of every parameter: the code's, then the task's, then the config file's.

    A value in the file that is not a parameter of the model, or that is outside its limits, is
    ignored rather than trusted.
    """
    values = {p.name: p.default for p in model.specs(task)}
    values.update(model.task_defaults.get(task, {}))
    wanted = ((overrides or {}).get(task) or {}).get(model.id, {})
    for spec in model.specs(task):
        if spec.name in wanted:
            try:
                values[spec.name] = check_value(spec, wanted[spec.name], task)
            except TrainError:
                continue
    return values


def resolve_params(
    model_id: str,
    task: str,
    given: dict[str, Any] | None,
    overrides: dict[str, dict[str, dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Validated parameters for a run: defaults with the user's choices on top."""
    model = model_def(model_id, task)
    return validate_params(model.specs(task), defaults_for(model, task, overrides), given, task)


def describe_catalog(
    task: str | None = None, overrides: dict[str, dict[str, dict[str, Any]]] | None = None
) -> list[dict[str, Any]]:
    """The catalog as the interface shows it."""
    out = []
    for model in CATALOG.values():
        if task is not None and task not in model.tasks:
            continue
        shown = [task] if task else list(model.tasks)
        out.append(
            {
                "id": model.id,
                "tasks": list(model.tasks),
                "complexity": model.complexity,
                "gpu": model.gpu,
                "note": model.note,
                "params": {t: [p.describe(t) for p in model.specs(t)] for t in shown},
                "defaults": {t: defaults_for(model, t, overrides) for t in shown},
            }
        )
    return out
