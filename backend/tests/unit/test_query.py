from pathlib import Path

import duckdb
import pytest

from mltp.datasets.query import Filter, QueryError, fetch_page

COLUMNS = [
    {"name": "id", "type": "BIGINT"},
    {"name": "name", "type": "VARCHAR"},
    {"name": "score", "type": "DOUBLE"},
    {"name": 'odd "col"; DROP', "type": "BIGINT"},
]


@pytest.fixture
def parquet(tmp_path: Path) -> Path:
    path = tmp_path / "data.parquet"
    con = duckdb.connect()
    con.execute(
        "COPY (SELECT i AS id, 'row ' || i AS name, "
        "CASE WHEN i % 10 = 0 THEN NULL ELSE i * 0.5 END AS score, "
        '(i % 3) AS "odd ""col""; DROP" FROM range(1, 1001) t(i)) '
        f"TO '{path.as_posix()}' (FORMAT parquet)"
    )
    con.close()
    return path


def page(parquet: Path, **options: object) -> object:
    return fetch_page(parquet, COLUMNS, offset=0, limit=5, **options)  # type: ignore[arg-type]


def test_first_page_is_in_file_order_with_the_total(parquet: Path) -> None:
    result = fetch_page(parquet, COLUMNS, offset=0, limit=3)

    assert result.columns == ["id", "name", "score", 'odd "col"; DROP']
    assert [r[0] for r in result.rows] == [1, 2, 3]
    assert result.total == 1000


def test_pages_do_not_overlap_or_skip(parquet: Path) -> None:
    seen: list[int] = []
    for offset in range(0, 1000, 250):
        seen += [r[0] for r in fetch_page(parquet, COLUMNS, offset=offset, limit=250).rows]

    assert seen == list(range(1, 1001))


def test_sort_descending_puts_nulls_last_and_is_stable(parquet: Path) -> None:
    result = fetch_page(parquet, COLUMNS, offset=0, limit=3, sort="score", descending=True)
    assert [r[0] for r in result.rows] == [999, 998, 997]

    ascending = fetch_page(parquet, COLUMNS, offset=990, limit=10, sort="score")
    assert all(r[2] is None for r in ascending.rows)  # the 100 nulls come at the end


@pytest.mark.parametrize(
    ("flt", "expected_total"),
    [
        (Filter(column="id", op="gt", value="990"), 10),
        (Filter(column="id", op="le", value="5"), 5),
        (Filter(column="id", op="eq", value="7"), 1),
        (Filter(column="id", op="ne", value="7"), 999),
        (Filter(column="name", op="contains", value="ROW 99"), 11),
        (Filter(column="score", op="is_null"), 100),
        (Filter(column="score", op="not_null"), 900),
        (Filter(column="score", op="ge", value="499.5"), 1),
    ],
)
def test_filters(parquet: Path, flt: Filter, expected_total: int) -> None:
    result = fetch_page(parquet, COLUMNS, offset=0, limit=500, filters=[flt])

    assert result.total == expected_total


def test_filters_combine_with_and(parquet: Path) -> None:
    result = fetch_page(
        parquet,
        COLUMNS,
        offset=0,
        limit=5,
        filters=[
            Filter(column="id", op="gt", value="100"),
            Filter(column="id", op="lt", value="110"),
        ],
    )

    assert result.total == 9


def test_a_column_with_quotes_and_sql_in_its_name_is_handled(parquet: Path) -> None:
    result = fetch_page(
        parquet,
        COLUMNS,
        offset=0,
        limit=5,
        sort='odd "col"; DROP',
        filters=[Filter(column='odd "col"; DROP', op="eq", value="2")],
    )

    assert result.total == 333
    assert all(r[3] == 2 for r in result.rows)


@pytest.mark.parametrize(
    "value",
    ["1; DROP TABLE x", "1 OR 1=1", "') OR ('1'='1", "1' --"],
)
def test_a_dangerous_value_is_just_a_value(parquet: Path, value: str) -> None:
    """It is passed as a parameter, so it is a string to compare, never SQL to run."""
    with pytest.raises(QueryError) as caught:  # not a number: a clean error, not an injection
        fetch_page(
            parquet, COLUMNS, offset=0, limit=5, filters=[Filter(column="id", op="eq", value=value)]
        )
    assert caught.value.code == "dataset.filter_invalid"

    text = fetch_page(
        parquet,
        COLUMNS,
        offset=0,
        limit=5,
        filters=[Filter(column="name", op="eq", value=value)],
    )
    assert text.total == 0


def test_an_unknown_column_is_refused(parquet: Path) -> None:
    with pytest.raises(QueryError) as caught:
        fetch_page(
            parquet,
            COLUMNS,
            offset=0,
            limit=5,
            filters=[Filter(column="id; DROP TABLE x", op="eq", value="1")],
        )
    assert caught.value.code == "dataset.filter_invalid"

    with pytest.raises(QueryError) as sort_caught:
        fetch_page(parquet, COLUMNS, offset=0, limit=5, sort="nope")
    assert sort_caught.value.code == "dataset.sort_invalid"


def test_a_comparison_without_a_value_is_refused(parquet: Path) -> None:
    with pytest.raises(QueryError):
        fetch_page(parquet, COLUMNS, offset=0, limit=5, filters=[Filter(column="id", op="gt")])


def test_too_many_filters_are_refused(parquet: Path) -> None:
    many = [Filter(column="id", op="not_null")] * 11
    with pytest.raises(QueryError):
        fetch_page(parquet, COLUMNS, offset=0, limit=5, filters=many)


def test_limit_is_capped(parquet: Path) -> None:
    result = fetch_page(parquet, COLUMNS, offset=0, limit=100_000)

    assert len(result.rows) == 500


def test_nan_and_dates_become_json_safe_values(tmp_path: Path) -> None:
    path = tmp_path / "t.parquet"
    con = duckdb.connect()
    con.execute(
        "COPY (SELECT 'nan'::DOUBLE AS x, DATE '2026-01-02' AS d, "
        "TIMESTAMP '2026-01-02 03:04:05' AS ts, 1.25::DECIMAL(5,2) AS m) "
        f"TO '{path.as_posix()}' (FORMAT parquet)"
    )
    con.close()
    columns = [
        {"name": "x", "type": "DOUBLE"},
        {"name": "d", "type": "DATE"},
        {"name": "ts", "type": "TIMESTAMP"},
        {"name": "m", "type": "DECIMAL(5,2)"},
    ]

    result = fetch_page(path, columns, offset=0, limit=5)

    assert result.rows == [[None, "2026-01-02", "2026-01-02 03:04:05", "1.25"]]


def test_a_decimal_column_can_be_filtered(tmp_path: Path) -> None:
    path = tmp_path / "t.parquet"
    con = duckdb.connect()
    con.execute(
        "COPY (SELECT i::DECIMAL(8,2) AS m FROM range(10) t(i)) "
        f"TO '{path.as_posix()}' (FORMAT parquet)"
    )
    con.close()

    result = fetch_page(
        path,
        [{"name": "m", "type": "DECIMAL(8,2)"}],
        offset=0,
        limit=5,
        filters=[Filter(column="m", op="ge", value="7.5")],
    )

    assert result.total == 2
