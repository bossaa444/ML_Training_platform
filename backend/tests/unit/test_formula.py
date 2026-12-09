import duckdb
import pytest

from mltp.datasets.formula import FormulaError, compile_formula

COLUMNS = [
    {"name": "temp", "type": "DOUBLE"},
    {"name": "qty", "type": "BIGINT"},
    {"name": "line", "type": "VARCHAR"},
    {"name": "ชื่อ เครื่อง", "type": "VARCHAR"},
    {"name": "day", "type": "DATE"},
]


def evaluate(formula: str, **values: object) -> object:
    """Run a formula over one row and return its value."""
    built = compile_formula(formula, COLUMNS)
    con = duckdb.connect()
    row = {
        "temp": 20.0,
        "qty": 3,
        "line": " L01 ",
        "ชื่อ เครื่อง": "เครื่องกด",
        "day": "2026-01-02",
        **values,
    }
    con.execute(
        'CREATE TABLE t(temp DOUBLE, qty BIGINT, line VARCHAR, "ชื่อ เครื่อง" VARCHAR, day DATE)'
    )
    con.execute("INSERT INTO t VALUES (?, ?, ?, ?, ?)", list(row.values()))
    result = con.execute(f"SELECT {built.sql} FROM t", built.params).fetchone()  # noqa: S608
    con.close()
    return result[0] if result else None


@pytest.mark.parametrize(
    ("formula", "expected"),
    [
        ("temp * 1.8 + 32", 68.0),
        ("[temp] * 1.8 + 32", 68.0),
        ("qty * 2 + 1", 7),
        ("qty - 5", -2),
        ("-qty", -3),
        ("(qty + 1) * 2", 8),
        ("qty % 2", 1),
        ("qty / 2", 1.5),
        ("ABS(0 - temp)", 20.0),
        ("round(temp / 3, 2)", 6.67),
        ("UPPER(TRIM(line))", "L01"),
        ("LOWER(trim(line))", "l01"),
        ("LENGTH(TRIM(line))", 3),
        ("CONCAT(TRIM(line), '-', qty)", "L01-3"),
        ("[ชื่อ เครื่อง]", "เครื่องกด"),
        ("2 * 3 + 4 * 5", 26),
        ("1e2 + 1", 101.0),
    ],
)
def test_formulas_compute(formula: str, expected: object) -> None:
    assert evaluate(formula) == pytest.approx(expected)  # type: ignore[arg-type]


def test_text_in_a_formula_is_a_value_not_sql() -> None:
    built = compile_formula("CONCAT(line, 'it''s; DROP TABLE t; --')", COLUMNS)

    assert "DROP" not in built.sql
    assert built.params == ["it's; DROP TABLE t; --"]
    assert evaluate("CONCAT(TRIM(line), 'it''s; DROP TABLE t; --')") == "L01it's; DROP TABLE t; --"


def test_dividing_by_zero_gives_an_empty_value() -> None:
    assert evaluate("temp / 0") is None
    assert evaluate("qty % 0") is None


def test_result_kinds() -> None:
    assert compile_formula("qty + 1", COLUMNS).kind == "int"
    assert compile_formula("qty + 1.5", COLUMNS).kind == "float"
    assert compile_formula("qty / 2", COLUMNS).kind == "float"
    assert compile_formula("UPPER(line)", COLUMNS).kind == "text"
    assert compile_formula("LENGTH(line)", COLUMNS).kind == "int"


@pytest.mark.parametrize(
    ("formula", "reason"),
    [
        ("", "empty"),
        ("   ", "empty"),
        ("nope + 1", "unknown_column"),
        ("[nope]", "unknown_column"),
        ("SQRT(temp)", "unknown_function"),
        ("temp +", "unexpected_token"),
        ("(temp + 1", "missing_bracket"),
        ("temp + 1)", "unexpected_token"),
        ("line + 1", "needs_number"),
        ("UPPER(temp)", "needs_text"),
        ("ABS(line)", "needs_number"),
        ("ABS(temp, qty)", "wrong_argument_count"),
        ("CONCAT(line)", "wrong_argument_count"),
        ("day + 1", "unsupported_column_type"),
        ("temp; DROP TABLE t", "unexpected_character"),
        ("temp -- comment", "unknown_column"),  # "--" is two minus signs, not a comment
        ("'open", "unterminated_text"),
        ("[temp", "bad_column_reference"),
        ("[]", "bad_column_reference"),
        ("ROUND(temp, qty)", "round_digits_must_be_a_whole_number"),
        ("1 + " * 300 + "1", "too_long"),
        ("(" * 60 + "1" + ")" * 60, "too_deep"),
    ],
)
def test_bad_formulas_are_refused_with_a_reason(formula: str, reason: str) -> None:
    with pytest.raises(FormulaError) as caught:
        compile_formula(formula, COLUMNS)

    assert caught.value.reason == reason
