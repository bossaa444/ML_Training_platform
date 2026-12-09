from pathlib import Path
from typing import Any

import duckdb
import pytest
from pydantic import ValidationError

from mltp.datasets.parquet import copy_to_parquet, describe_parquet
from mltp.datasets.prepare import preview_recipe, validate_recipe
from mltp.datasets.recipe import Recipe, compile_recipe

COLUMNS = [
    {"name": "id", "type": "BIGINT"},
    {"name": "name", "type": "VARCHAR"},
    {"name": "temp", "type": "DOUBLE"},
    {"name": "qty", "type": "BIGINT"},
    {"name": "code", "type": "VARCHAR"},
]


@pytest.fixture
def parquet(tmp_path: Path) -> Path:
    """Ten rows in a known order, with gaps, repeats and text that is not always a number."""
    path = tmp_path / "data.parquet"
    con = duckdb.connect()
    con.execute(
        """COPY (SELECT id, name, temp::DOUBLE AS temp, qty, code FROM (VALUES
            (1, 'a', 10.0, 1, '5'),
            (2, 'b', NULL, 2, '7'),
            (3, 'c', 30.0, NULL, 'x'),
            (4, 'a', NULL, 4, '5'),
            (5, 'b', 50.0, 5, '9'),
            (6, 'a', 10.0, 1, '5'),
            (7, 'd', NULL, 7, NULL),
            (8, 'e', 80.0, 8, '2'),
            (9, 'c', 30.0, NULL, 'x'),
            (10, NULL, 100.0, 10, '3')
        ) t(id, name, temp, qty, code)) """
        f"TO '{path.as_posix()}' (FORMAT parquet)"
    )
    con.close()
    return path


def run(parquet: Path, steps: list[dict[str, Any]], upto: int | None = None) -> Any:
    return preview_recipe(
        parquet, COLUMNS, Recipe.model_validate({"steps": steps}), upto=upto, limit=100
    )


def column(preview: Any, name: str) -> list[Any]:
    index = [c["name"] for c in preview.columns].index(name)
    return [row[index] for row in preview.rows]


# ---- each step ------------------------------------------------------------------------------


def test_no_steps_returns_the_table_unchanged(parquet: Path) -> None:
    result = run(parquet, [])

    assert result.problem is None
    assert result.total == 10
    assert column(result, "id") == list(range(1, 11))


def test_drop_columns(parquet: Path) -> None:
    result = run(parquet, [{"op": "drop_columns", "columns": ["name", "code"]}])

    assert [c["name"] for c in result.columns] == ["id", "temp", "qty"]


def test_dropping_every_column_is_refused(parquet: Path) -> None:
    result = run(parquet, [{"op": "drop_columns", "columns": [c["name"] for c in COLUMNS]}])

    assert result.problem is not None
    assert result.problem.reason == "cannot_drop_every_column"


def test_cast_text_to_a_number_leaves_empty_what_is_not_a_number(parquet: Path) -> None:
    result = run(parquet, [{"op": "cast", "column": "code", "to": "integer"}])

    assert [c["type"] for c in result.columns][-1] == "BIGINT"
    assert column(result, "code") == [5, 7, None, 5, 9, 5, None, 2, None, 3]


def test_cast_a_number_to_text(parquet: Path) -> None:
    result = run(parquet, [{"op": "cast", "column": "qty", "to": "text"}])

    assert column(result, "qty")[:3] == ["1", "2", None]


def test_fill_missing_with_a_value(parquet: Path) -> None:
    result = run(
        parquet, [{"op": "fill_missing", "column": "temp", "method": "value", "value": "0"}]
    )

    assert column(result, "temp") == [10.0, 0.0, 30.0, 0.0, 50.0, 10.0, 0.0, 80.0, 30.0, 100.0]


def test_fill_missing_text_with_a_word(parquet: Path) -> None:
    result = run(
        parquet, [{"op": "fill_missing", "column": "name", "method": "value", "value": "none"}]
    )

    assert column(result, "name")[-1] == "none"


def test_fill_missing_with_the_mean_and_the_median(parquet: Path) -> None:
    present = [10.0, 30.0, 50.0, 10.0, 80.0, 30.0, 100.0]
    mean = sum(present) / len(present)
    result = run(parquet, [{"op": "fill_missing", "column": "temp", "method": "mean"}])
    assert column(result, "temp")[1] == pytest.approx(mean)
    assert [c["type"] for c in result.columns][2] == "DOUBLE"

    median = run(parquet, [{"op": "fill_missing", "column": "temp", "method": "median"}])
    assert column(median, "temp")[1] == 30.0  # the middle of 7 values


def test_fill_missing_with_the_mean_turns_a_whole_number_column_into_decimals(
    parquet: Path,
) -> None:
    result = run(parquet, [{"op": "fill_missing", "column": "qty", "method": "mean"}])

    assert [c["type"] for c in result.columns][3] == "DOUBLE"
    assert column(result, "qty")[2] == pytest.approx(38 / 8)


def test_mean_of_text_is_refused(parquet: Path) -> None:
    result = run(parquet, [{"op": "fill_missing", "column": "name", "method": "mean"}])

    assert result.problem is not None
    assert result.problem.reason == "needs_number"


def test_fill_forward_uses_the_previous_row_and_leaves_leading_gaps(parquet: Path) -> None:
    result = run(parquet, [{"op": "fill_missing", "column": "temp", "method": "previous"}])

    assert column(result, "temp") == [10.0, 10.0, 30.0, 30.0, 50.0, 10.0, 10.0, 80.0, 30.0, 100.0]


def test_a_fill_value_that_does_not_fit_the_column_points_at_its_step(parquet: Path) -> None:
    result = run(
        parquet,
        [
            {"op": "drop_columns", "columns": ["code"]},
            {"op": "fill_missing", "column": "temp", "method": "value", "value": "abc"},
        ],
    )

    assert result.problem is not None
    assert (result.problem.step, result.problem.reason) == (1, "bad_value")
    assert result.shown_after == 1  # the rows stop before the step that cannot run


def test_filter_keeps_rows_that_match_every_condition(parquet: Path) -> None:
    result = run(
        parquet,
        [
            {
                "op": "filter",
                "conditions": [
                    {"column": "temp", "op": "not_null"},
                    {"column": "id", "op": "gt", "value": "2"},
                ],
            }
        ],
    )

    assert column(result, "id") == [3, 5, 6, 8, 9, 10]
    assert result.total == 6


def test_dedupe_whole_rows_keeps_the_first(parquet: Path) -> None:
    # rows 3 and 9 differ in id, so use a subset that ignores it
    result = run(parquet, [{"op": "dedupe", "columns": ["name", "temp", "qty", "code"]}])

    assert column(result, "id") == [1, 2, 3, 4, 5, 7, 8, 10]  # 6 repeats 1, 9 repeats 3


def test_dedupe_by_a_subset(parquet: Path) -> None:
    result = run(parquet, [{"op": "dedupe", "columns": ["name"]}])

    assert column(result, "id") == [1, 2, 3, 7, 8, 10]  # first of a, b, c, d, e and of null


def test_dedupe_with_no_columns_compares_the_whole_row(parquet: Path) -> None:
    assert run(parquet, [{"op": "dedupe"}]).total == 10  # every id differs


def test_formula_adds_a_column(parquet: Path) -> None:
    result = run(
        parquet,
        [{"op": "formula", "name": "temp_f", "expression": "temp * 1.8 + 32"}],
    )

    assert [c["name"] for c in result.columns][-1] == "temp_f"
    assert column(result, "temp_f")[:3] == [50.0, None, 86.0]


def test_formula_needs_a_new_name(parquet: Path) -> None:
    result = run(parquet, [{"op": "formula", "name": "temp", "expression": "qty + 1"}])

    assert result.problem is not None
    assert result.problem.reason == "name_exists"


def test_formula_errors_name_the_step_and_the_reason(parquet: Path) -> None:
    result = run(parquet, [{"op": "formula", "name": "x", "expression": "qty + nope"}])

    assert result.problem is not None
    assert (result.problem.step, result.problem.reason) == (0, "formula_unknown_column")
    assert result.problem.detail == "nope"


# ---- chains, previews and errors ------------------------------------------------------------


def test_steps_see_the_result_of_the_steps_before_them(parquet: Path) -> None:
    result = run(
        parquet,
        [
            {"op": "cast", "column": "code", "to": "integer"},
            {"op": "formula", "name": "both", "expression": "code * 10 + qty"},
            {"op": "filter", "conditions": [{"column": "both", "op": "gt", "value": "60"}]},
        ],
    )

    assert column(result, "id") == [2, 5]  # 7*10+2=72, 9*10+5=95


def test_preview_after_an_earlier_step(parquet: Path) -> None:
    steps = [
        {"op": "drop_columns", "columns": ["name"]},
        {"op": "filter", "conditions": [{"column": "id", "op": "le", "value": "3"}]},
    ]

    before = run(parquet, steps, upto=1)
    after = run(parquet, steps, upto=2)
    original = run(parquet, steps, upto=0)

    assert (original.total, before.total, after.total) == (10, 10, 3)
    assert [c["name"] for c in original.columns] == ["id", "name", "temp", "qty", "code"]
    assert "name" not in [c["name"] for c in before.columns]


def test_schemas_list_the_columns_going_into_every_step(parquet: Path) -> None:
    result = run(
        parquet,
        [
            {"op": "drop_columns", "columns": ["name"]},
            {"op": "formula", "name": "x", "expression": "id + 1"},
        ],
    )

    names = [[c["name"] for c in s] for s in result.schemas]
    assert names == [
        ["id", "name", "temp", "qty", "code"],
        ["id", "temp", "qty", "code"],
        ["id", "temp", "qty", "code", "x"],
    ]


def test_a_broken_step_stops_the_rows_before_it_and_later_steps_are_still_checked(
    parquet: Path,
) -> None:
    result = run(
        parquet,
        [
            {"op": "drop_columns", "columns": ["name"]},
            {"op": "cast", "column": "name", "to": "text"},  # name is gone
            {"op": "filter", "conditions": [{"column": "id", "op": "gt", "value": "1"}]},
        ],
    )

    assert result.problem is not None
    assert (result.problem.step, result.problem.reason) == (1, "unknown_column")
    assert result.shown_after == 1
    assert result.total == 10  # the table as it is after the first step


def test_an_unfinished_step_asks_for_the_missing_field(parquet: Path) -> None:
    result = run(parquet, [{"op": "cast"}])

    assert result.problem is not None
    assert result.problem.reason == "missing_field"


@pytest.mark.parametrize(
    "step",
    [
        {"op": "rm -rf"},
        {"op": "cast", "column": "id", "to": "integer; DROP TABLE x"},
        {"op": "fill_missing", "column": "id", "method": "sql"},
    ],
)
def test_unknown_steps_and_options_are_rejected_by_the_model(step: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        Recipe.model_validate({"steps": [step]})


def test_column_names_with_quotes_are_quoted(parquet: Path, tmp_path: Path) -> None:
    path = tmp_path / "odd.parquet"
    con = duckdb.connect()
    con.execute(
        f"""COPY (SELECT 1 AS "a ""b""; DROP", 2 AS c) TO '{path.as_posix()}' (FORMAT parquet)"""
    )
    con.close()
    columns = [{"name": 'a "b"; DROP', "type": "INTEGER"}, {"name": "c", "type": "INTEGER"}]
    recipe = Recipe.model_validate(
        {"steps": [{"op": "formula", "name": "s", "expression": '[a "b"; DROP] + c'}]}
    )

    result = preview_recipe(path, columns, recipe, upto=None)

    assert result.problem is None
    assert result.rows == [[1, 2, 3]]


def test_a_dataset_column_named_like_the_row_marker_is_refused(tmp_path: Path) -> None:
    path = tmp_path / "t.parquet"
    con = duckdb.connect()
    con.execute(f"COPY (SELECT 1 AS __rn) TO '{path.as_posix()}' (FORMAT parquet)")
    con.close()

    result = preview_recipe(
        path, [{"name": "__rn", "type": "INTEGER"}], Recipe(steps=[]), upto=None
    )

    assert result.problem is not None
    assert result.problem.reason == "reserved_column_name"


# ---- saving ---------------------------------------------------------------------------------


def write(parquet: Path, steps: list[dict[str, Any]], out: Path) -> None:
    recipe = Recipe.model_validate({"steps": steps})
    compiled = compile_recipe(recipe, parquet, COLUMNS)
    assert compiled.failed_at is None
    copy_to_parquet(
        compiled.sql,
        compiled.params,
        out,
        memory_limit="256MB",
        threads=2,
        tmp_dir=out.parent / "tmp",
        should_stop=lambda: False,
        on_progress=None,
    )


STEPS: list[dict[str, Any]] = [
    {"op": "cast", "column": "code", "to": "integer"},
    {"op": "fill_missing", "column": "temp", "method": "mean"},
    {"op": "fill_missing", "column": "name", "method": "value", "value": "none"},
    {"op": "formula", "name": "score", "expression": "temp / 3 + qty"},
    {"op": "dedupe", "columns": ["name", "code"]},
    {"op": "filter", "conditions": [{"column": "id", "op": "gt", "value": "1"}]},
]


def test_saved_file_matches_the_preview(parquet: Path, tmp_path: Path) -> None:
    out = tmp_path / "out.parquet"
    write(parquet, STEPS, out)

    rows, columns = describe_parquet(out)
    preview = run(parquet, STEPS)

    assert rows == preview.total
    assert [c["name"] for c in columns] == [c["name"] for c in preview.columns]
    con = duckdb.connect()
    saved = con.execute(f"SELECT * FROM read_parquet('{out.as_posix()}')").fetchall()
    con.close()
    assert [row[0] for row in saved] == column(preview, "id")


def test_the_same_recipe_gives_the_same_table_every_time(parquet: Path, tmp_path: Path) -> None:
    first, second = tmp_path / "a.parquet", tmp_path / "b.parquet"
    write(parquet, STEPS, first)
    write(parquet, STEPS, second)

    con = duckdb.connect()
    rows = [
        con.execute(
            f"SELECT * FROM read_parquet('{p.as_posix()}', file_row_number=true) "
            "ORDER BY file_row_number"
        ).fetchall()
        for p in (first, second)
    ]
    con.close()
    assert rows[0] == rows[1]


def test_a_large_table_gives_identical_results_run_after_run(tmp_path: Path) -> None:
    """Filling with a mean of a million floats must not drift with thread timing."""
    source = tmp_path / "big.parquet"
    con = duckdb.connect()
    con.execute(
        "COPY (SELECT i AS id, CASE WHEN i % 7 = 0 THEN NULL ELSE random() * 1000 END AS x "
        f"FROM range(1000000) t(i)) TO '{source.as_posix()}' (FORMAT parquet)"
    )
    con.close()
    columns = [{"name": "id", "type": "BIGINT"}, {"name": "x", "type": "DOUBLE"}]
    recipe = Recipe.model_validate(
        {"steps": [{"op": "fill_missing", "column": "x", "method": "mean"}]}
    )
    compiled = compile_recipe(recipe, source, columns)
    outputs = []
    for n in range(4):
        out = tmp_path / f"out{n}.parquet"
        copy_to_parquet(
            compiled.sql,
            compiled.params,
            out,
            memory_limit="512MB",
            threads=4,
            tmp_dir=tmp_path / "tmp",
            should_stop=lambda: False,
            on_progress=None,
        )
        outputs.append(out)

    con = duckdb.connect()
    filled = [
        con.execute(
            f"SELECT x FROM read_parquet('{p.as_posix()}') WHERE id % 7 = 0 LIMIT 1"
        ).fetchone()
        for p in outputs
    ]
    ordered = [
        con.execute(
            f"SELECT hash(list(id ORDER BY id)) FROM read_parquet('{p.as_posix()}')"
        ).fetchone()
        for p in outputs
    ]
    con.close()
    assert len(set(filled)) == 1
    assert len(set(ordered)) == 1


def test_validate_recipe_needs_steps_and_catches_every_problem(parquet: Path) -> None:
    empty = validate_recipe(parquet, COLUMNS, Recipe(steps=[]))
    assert empty is not None
    assert empty.reason == "no_steps"

    good = Recipe.model_validate({"steps": STEPS})
    assert validate_recipe(parquet, COLUMNS, good) is None

    bad = Recipe.model_validate({"steps": [*STEPS, {"op": "cast", "column": "gone", "to": "text"}]})
    problem = validate_recipe(parquet, COLUMNS, bad)
    assert problem is not None
    assert (problem.step, problem.reason) == (len(STEPS), "unknown_column")
