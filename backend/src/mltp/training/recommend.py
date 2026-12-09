"""Which model to try, and what kind of problem a target column describes.

Both are plain functions of a few numbers, moved here from the old Streamlit app so the rules
can be tested and shown in the interface.
"""

from typing import Literal

from mltp.training.catalog import CATALOG, CLASSIFICATION, REGRESSION

Goal = Literal["balanced", "accuracy", "speed", "interpretability"]
Skill = Literal["beginner", "intermediate", "expert"]

SMALL_ROWS = 1_000
MEDIUM_ROWS = 10_000
BEGINNER_MODELS = {"random_forest", "logistic_regression", "decision_tree", "linear_regression"}
MAX_SUGGESTIONS = 5


def get_model_recommendation(
    rows: int,
    has_categorical: bool,
    goal: Goal,
    skill_level: Skill,
    task: str,
) -> list[str]:
    """Up to five model ids worth trying first, best guess first.

    The size of the table sets the starting list, the goal moves its favourites to the front, a
    beginner is kept to the simple models, and only models that can do ``task`` are returned.
    """
    if rows < SMALL_ROWS:
        picks = ["random_forest", "logistic_regression", "decision_tree"]
    elif rows < MEDIUM_ROWS:
        picks = ["random_forest", "xgboost", "gradient_boosting"]
    else:
        picks = ["lightgbm", "xgboost", "neural_network"]
    if has_categorical:
        picks.insert(0, "catboost")
    if goal == "accuracy":
        picks = ["xgboost", "lightgbm", "catboost", *picks]
    elif goal == "speed":
        picks = ["lightgbm", "extra_trees", "logistic_regression", *picks]
    elif goal == "interpretability":
        picks = ["decision_tree", "logistic_regression", "random_forest", *picks]

    if task == REGRESSION:
        # the same ideas, in the names a regression has: its simple, readable model is linear
        picks = [("linear_regression" if m == "logistic_regression" else m) for m in picks]
    if skill_level == "beginner":
        picks = [m for m in picks if m in BEGINNER_MODELS]

    seen: set[str] = set()
    result: list[str] = []
    for model in picks:
        if model in seen or model not in CATALOG or task not in CATALOG[model].tasks:
            continue
        seen.add(model)
        result.append(model)
    if not result:  # a beginner asking for something no simple model does
        result = ["random_forest"]
    return result[:MAX_SUGGESTIONS]


def data_size_label(rows: int) -> Literal["small", "medium", "large"]:
    return "small" if rows < SMALL_ROWS else ("medium" if rows < MEDIUM_ROWS else "large")


# ---- guessing the kind of problem ------------------------------------------------------------

# A whole-number column with this few distinct values is more likely a label than a quantity.
MAX_LABEL_VALUES = 20
MAX_LABEL_SHARE = 0.05


def guess_task(kind: str, type_name: str, distinct: int, rows: int) -> tuple[str, str]:
    """``(task, reason)`` for a target column.

    ``kind`` is the column kind from the profile (``numeric``, ``text``, ``boolean`` or
    ``temporal``). Text and yes/no columns are classes. A decimal column is a quantity. A
    whole-number column is a class only if it has few distinct values compared with its rows.
    """
    if kind in ("text", "boolean"):
        return CLASSIFICATION, "text_or_boolean"
    if kind == "temporal":
        return REGRESSION, "temporal"
    if distinct <= 2:
        return CLASSIFICATION, "two_values"
    whole = type_name.upper().startswith(
        ("TINYINT", "SMALLINT", "INTEGER", "BIGINT", "HUGEINT", "UTINYINT", "USMALLINT")
    ) or type_name.upper().startswith(("UINTEGER", "UBIGINT", "UHUGEINT"))
    if whole and distinct <= MAX_LABEL_VALUES and distinct <= max(2, rows * MAX_LABEL_SHARE):
        return CLASSIFICATION, "few_whole_numbers"
    return REGRESSION, "many_values"
