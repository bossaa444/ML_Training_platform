"""The scikit-learn pipeline: fill gaps, scale, encode, then the model.

The pipeline takes the raw columns (numbers, text, dates) and does everything else itself, so
a saved model can be given a new table without any of the preparation being repeated by hand.
"""

from typing import Any

import numpy as np
import pandas as pd
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.compose import ColumnTransformer
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

SEP = "\x00"  # between a column and what was made from it in a feature name
MAX_CATEGORIES = 30  # more kinds than this in a text column are grouped as "other"
DATE_PARTS = ("year", "month", "day", "weekday", "hour")


class DateParts(BaseEstimator, TransformerMixin):  # type: ignore[misc]
    """Turns date columns into numbers a model can use: year, month, day, weekday and hour."""

    def fit(self, X: pd.DataFrame, y: Any = None) -> "DateParts":
        self.columns_ = list(X.columns)
        return self

    def transform(self, X: pd.DataFrame) -> np.ndarray:
        pieces: list[np.ndarray] = []
        for name in self.columns_:
            stamps = pd.to_datetime(X[name], errors="coerce")
            parts = (
                stamps.dt.year,
                stamps.dt.month,
                stamps.dt.day,
                stamps.dt.day_of_week,
                stamps.dt.hour,
            )
            pieces.extend(part.to_numpy(dtype="float64", na_value=np.nan) for part in parts)
        return np.column_stack(pieces) if pieces else np.empty((len(X), 0))

    def get_feature_names_out(self, input_features: Any = None) -> np.ndarray:
        return np.array([f"{c}{SEP}{p}" for c in self.columns_ for p in DATE_PARTS], dtype=object)


def combine_name(feature: str, category: Any) -> str:
    """The name of a one-hot column. Module level, because a lambda cannot be saved with a model."""
    return f"{feature}{SEP}{category}"


def build_pipeline(
    estimator: Any,
    numeric: list[str],
    categorical: list[str],
    datetime: list[str],
    scale: bool,
) -> Pipeline:
    """Preparation for each kind of column, followed by ``estimator``."""
    parts: list[tuple[str, Any, list[str]]] = []
    if numeric:
        steps: list[tuple[str, Any]] = [("fill", SimpleImputer(strategy="median"))]
        if scale:
            steps.append(("scale", StandardScaler()))
        parts.append(("numeric", Pipeline(steps), numeric))
    if categorical:
        encoder = OneHotEncoder(
            handle_unknown="infrequent_if_exist",
            max_categories=MAX_CATEGORIES,
            sparse_output=False,
            feature_name_combiner=combine_name,
        )
        parts.append(
            (
                "categorical",
                Pipeline([("fill", SimpleImputer(strategy="most_frequent")), ("encode", encoder)]),
                categorical,
            )
        )
    if datetime:
        steps = [("parts", DateParts()), ("fill", SimpleImputer(strategy="median"))]
        if scale:
            steps.append(("scale", StandardScaler()))
        parts.append(("datetime", Pipeline(steps), datetime))
    prepare = ColumnTransformer(
        parts, remainder="drop", sparse_threshold=0.0, verbose_feature_names_out=False
    )
    return Pipeline([("prepare", prepare), ("model", estimator)])


def source_column(feature_name: str) -> str:
    """The original column a prepared feature came from."""
    return feature_name.split(SEP, 1)[0]
