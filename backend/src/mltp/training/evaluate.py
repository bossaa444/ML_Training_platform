"""Scores and the data behind the result charts, all as plain numbers ready for JSON."""

import math
from typing import Any

import numpy as np
from sklearn.inspection import permutation_importance
from sklearn.metrics import (
    accuracy_score,
    balanced_accuracy_score,
    confusion_matrix,
    f1_score,
    log_loss,
    mean_absolute_error,
    precision_recall_fscore_support,
    r2_score,
    roc_auc_score,
    roc_curve,
)
from sklearn.preprocessing import label_binarize

from mltp.training.pipeline import source_column

MAX_CURVE_POINTS = 200
MAX_ROC_CLASSES = 10
MAX_RESIDUAL_POINTS = 2000
RESIDUAL_BINS = 30
TOP_FEATURES = 30
PERMUTATION_ROWS = 3000
MAX_MATRIX_CLASSES = 50


def clean(value: Any) -> Any:
    """``value`` with numpy types turned into Python ones and NaN or infinity into ``None``."""
    if isinstance(value, dict):
        return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [clean(v) for v in value]
    if isinstance(value, np.ndarray):
        return clean(value.tolist())
    if isinstance(value, np.generic):
        return clean(value.item())
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    return value


def _thin(values: np.ndarray, limit: int) -> np.ndarray:
    """At most ``limit`` evenly spaced items of ``values``, always keeping the first and last."""
    if len(values) <= limit:
        return values
    return np.asarray(values[np.unique(np.linspace(0, len(values) - 1, limit).astype(int))])


# ---- classification --------------------------------------------------------------------------


def _scores(pipeline: Any, X: Any) -> np.ndarray | None:
    """Probabilities if the model gives them, else its raw scores, else nothing."""
    try:
        if hasattr(pipeline, "predict_proba"):
            return np.asarray(pipeline.predict_proba(X))
        if hasattr(pipeline, "decision_function"):
            return np.asarray(pipeline.decision_function(X))
    except (AttributeError, NotImplementedError):
        return None
    return None


def classification_report(
    pipeline: Any,
    X_test: Any,
    y_test: np.ndarray,
    classes: list[str],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """``(metrics, report)`` for a classifier on the test rows. ``y_test`` holds class numbers."""
    predicted = np.asarray(pipeline.predict(X_test))
    labels = list(range(len(classes)))
    metrics: dict[str, Any] = {
        "accuracy": accuracy_score(y_test, predicted),
        "balanced_accuracy": balanced_accuracy_score(y_test, predicted),
        "precision_macro": precision_recall_fscore_support(
            y_test, predicted, labels=labels, average="macro", zero_division=0
        )[0],
        "recall_macro": precision_recall_fscore_support(
            y_test, predicted, labels=labels, average="macro", zero_division=0
        )[1],
        "f1_macro": f1_score(y_test, predicted, labels=labels, average="macro", zero_division=0),
        "f1_weighted": f1_score(
            y_test, predicted, labels=labels, average="weighted", zero_division=0
        ),
    }
    precision, recall, f1, support = precision_recall_fscore_support(
        y_test, predicted, labels=labels, zero_division=0
    )
    report: dict[str, Any] = {
        "per_class": [
            {
                "label": classes[i],
                "precision": precision[i],
                "recall": recall[i],
                "f1": f1[i],
                "support": int(support[i]),
            }
            for i in labels
        ]
    }
    if len(classes) <= MAX_MATRIX_CLASSES:
        report["confusion_matrix"] = {
            "labels": classes,
            "matrix": confusion_matrix(y_test, predicted, labels=labels),
        }

    scores = _scores(pipeline, X_test)
    if scores is not None and len(np.unique(y_test)) > 1:
        _add_roc(metrics, report, scores, y_test, classes, bool(hasattr(pipeline, "predict_proba")))
    return metrics, report


def _add_roc(
    metrics: dict[str, Any],
    report: dict[str, Any],
    scores: np.ndarray,
    y_test: np.ndarray,
    classes: list[str],
    probabilities: bool,
) -> None:
    count = len(classes)
    try:
        if count == 2:
            positive = scores[:, 1] if scores.ndim == 2 else scores
            metrics["roc_auc"] = roc_auc_score(y_test, positive)
            fpr, tpr, _ = roc_curve(y_test, positive)
            keep = _thin(np.arange(len(fpr)), MAX_CURVE_POINTS)
            report["roc"] = {
                "curves": [
                    {
                        "label": classes[1],
                        "fpr": fpr[keep],
                        "tpr": tpr[keep],
                        "auc": metrics["roc_auc"],
                    }
                ]
            }
        elif scores.ndim == 2 and scores.shape[1] == count:
            present = [i for i in range(count) if (y_test == i).any() and (y_test != i).any()]
            if not present:
                return
            truth = label_binarize(y_test, classes=list(range(count)))
            if probabilities and len(present) == count:
                metrics["roc_auc"] = roc_auc_score(
                    y_test, scores, multi_class="ovr", average="macro", labels=list(range(count))
                )
            order = sorted(present, key=lambda i: -int((y_test == i).sum()))[:MAX_ROC_CLASSES]
            curves = []
            for i in order:
                fpr, tpr, _ = roc_curve(truth[:, i], scores[:, i])
                keep = _thin(np.arange(len(fpr)), MAX_CURVE_POINTS // 2)
                auc = roc_auc_score(truth[:, i], scores[:, i])
                curves.append({"label": classes[i], "fpr": fpr[keep], "tpr": tpr[keep], "auc": auc})
            report["roc"] = {"curves": curves}
        if probabilities and scores.ndim == 2 and scores.shape[1] == count:
            metrics["log_loss"] = log_loss(y_test, scores, labels=list(range(count)))
    except ValueError:
        # a score that cannot be computed (one class missing in the test rows, say) is left out
        return


# ---- regression ------------------------------------------------------------------------------


def regression_report(
    pipeline: Any,
    X_test: Any,
    y_test: np.ndarray,
    seed: int,
) -> tuple[dict[str, Any], dict[str, Any]]:
    predicted = np.asarray(pipeline.predict(X_test), dtype=float)
    residual = y_test - predicted
    metrics = {
        "r2": r2_score(y_test, predicted),
        "rmse": float(np.sqrt(np.mean(residual**2))),
        "mae": mean_absolute_error(y_test, predicted),
        "median_abs_error": float(np.median(np.abs(residual))),
    }
    rng = np.random.default_rng(seed)
    pick = np.sort(
        rng.choice(len(y_test), size=min(len(y_test), MAX_RESIDUAL_POINTS), replace=False)
    )
    counts, edges = np.histogram(residual, bins=RESIDUAL_BINS)
    report = {
        "residuals": {
            "actual": y_test[pick],
            "predicted": predicted[pick],
            "histogram": {"edges": edges, "counts": counts},
            "mean": float(np.mean(residual)),
            "std": float(np.std(residual)),
        }
    }
    return metrics, report


# ---- importance ------------------------------------------------------------------------------


def feature_importance(
    pipeline: Any,
    X_test: Any,
    y_test: np.ndarray,
    task: str,
    seed: int,
) -> dict[str, Any]:
    """How much each original column matters, as shares that add up to 1.

    Models that report their own importance (trees, boosting, linear) are asked. For the rest the
    columns are shuffled one at a time on a sample of the test rows and the loss in score is
    measured, which also works for models with no inside to look at.
    """
    model = pipeline.named_steps["model"]
    names = [str(n) for n in pipeline.named_steps["prepare"].get_feature_names_out()]
    method = "model"
    raw: np.ndarray | None = None
    if hasattr(model, "feature_importances_"):
        raw = np.asarray(model.feature_importances_, dtype=float)
    elif hasattr(model, "coef_"):
        raw = np.abs(np.asarray(model.coef_, dtype=float))
        if raw.ndim > 1:
            raw = raw.mean(axis=0)
        raw = raw.ravel()
    if raw is not None and len(raw) == len(names):
        grouped: dict[str, float] = {}
        for name, value in zip(names, raw, strict=True):
            column = source_column(name)
            grouped[column] = grouped.get(column, 0.0) + float(value)
    else:
        method = "permutation"
        rng = np.random.default_rng(seed)
        rows = len(y_test)
        pick = np.sort(rng.choice(rows, size=min(rows, PERMUTATION_ROWS), replace=False))
        scoring = "accuracy" if task == "classification" else "r2"
        result = permutation_importance(
            pipeline,
            X_test.iloc[pick],
            y_test[pick],
            scoring=scoring,
            n_repeats=3,
            random_state=seed,
            n_jobs=1,
        )
        grouped = dict(
            zip(X_test.columns, np.clip(result.importances_mean, 0, None).tolist(), strict=True)
        )

    total = sum(max(v, 0.0) for v in grouped.values())
    ranked = sorted(grouped.items(), key=lambda kv: -kv[1])[:TOP_FEATURES]
    return {
        "method": method,
        "items": [
            {"feature": name, "importance": (max(v, 0.0) / total) if total > 0 else 0.0}
            for name, v in ranked
        ],
    }
