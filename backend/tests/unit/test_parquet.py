from pathlib import Path

import duckdb
import pytest

from mltp.datasets.parquet import Cancelled, CsvInvalid, convert_csv_to_parquet


def convert(csv: Path, tmp_path: Path, **kwargs: object):  # type: ignore[no-untyped-def]
    options = {"memory_limit": "512MB", "threads": 2, "tmp_dir": tmp_path / "tmp", **kwargs}
    return convert_csv_to_parquet(csv, tmp_path / "out" / "data.parquet", **options)  # type: ignore[arg-type]


def read(parquet: Path, sql: str) -> list[tuple[object, ...]]:
    con = duckdb.connect()
    try:
        return con.execute(sql.replace("$FILE", f"'{parquet.as_posix()}'")).fetchall()
    finally:
        con.close()


def test_converts_and_reports_rows_columns_and_types(tmp_path: Path) -> None:
    csv = tmp_path / "a.csv"
    csv.write_text(
        "id,name,score,when\n1,ann,1.5,2026-01-02\n2,bob,2.5,2026-01-03\n", encoding="utf-8"
    )

    result = convert(csv, tmp_path)

    assert result.rows == 2
    assert result.types_inferred is True
    assert [c["name"] for c in result.columns] == ["id", "name", "score", "when"]
    types = {c["name"]: c["type"] for c in result.columns}
    assert types["id"] == "BIGINT"
    assert types["score"] == "DOUBLE"
    assert types["name"] == "VARCHAR"
    assert types["when"] == "DATE"
    assert result.size_bytes > 0
    assert not (tmp_path / "out" / "data.parquet.part").exists()


def test_keeps_thai_and_chinese_text(tmp_path: Path) -> None:
    csv = tmp_path / "a.csv"
    csv.write_text("ชื่อ,城市\nสมชาย,北京\n", encoding="utf-8")

    result = convert(csv, tmp_path)

    assert [c["name"] for c in result.columns] == ["ชื่อ", "城市"]
    assert read(tmp_path / "out" / "data.parquet", 'SELECT "ชื่อ", "城市" FROM $FILE') == [
        ("สมชาย", "北京")
    ]


def test_a_late_non_numeric_value_does_not_lose_or_break_the_column(tmp_path: Path) -> None:
    """DuckDB 2 re-infers the column as text when it meets "N/A" after a run of numbers."""
    csv = tmp_path / "a.csv"
    lines = (
        ["n,v"] + [f"{i},{i}" for i in range(50)] + ["50,N/A"] + [f"{i},{i}" for i in range(51, 60)]
    )
    csv.write_text("\n".join(lines) + "\n", encoding="utf-8")

    result = convert(csv, tmp_path, sample_size=10)

    assert result.rows == 60
    assert {c["name"]: c["type"] for c in result.columns} == {"n": "BIGINT", "v": "VARCHAR"}
    assert read(tmp_path / "out" / "data.parquet", "SELECT v FROM $FILE WHERE v = 'N/A'") == [
        ("N/A",)
    ]


def test_if_type_inference_fails_the_import_is_retried_with_every_column_as_text(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The safety net. DuckDB usually copes, so force the first attempt to fail to prove it."""
    import mltp.datasets.parquet as module

    csv = tmp_path / "a.csv"
    csv.write_text("n,v\n1,2\n3,4\n", encoding="utf-8")
    real_copy = module._copy
    attempts: list[bool] = []

    def flaky(*args: object, **kwargs: object) -> None:
        attempts.append(bool(kwargs["all_varchar"]))
        if not kwargs["all_varchar"]:
            raise duckdb.ConversionException("Could not convert string 'x' to INT64")
        real_copy(*args, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(module, "_copy", flaky)

    result = convert(csv, tmp_path)

    assert attempts == [False, True]
    assert result.types_inferred is False
    assert {c["type"] for c in result.columns} == {"VARCHAR"}
    assert result.rows == 2


def test_if_even_the_text_retry_fails_the_error_is_reported(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import mltp.datasets.parquet as module

    csv = tmp_path / "a.csv"
    csv.write_text("n,v\n1,2\n", encoding="utf-8")

    def always_fail(*_args: object, **_kwargs: object) -> None:
        raise duckdb.InvalidInputException("Error when sniffing file")

    monkeypatch.setattr(module, "_copy", always_fail)

    with pytest.raises(CsvInvalid) as caught:
        convert(csv, tmp_path)

    assert caught.value.code == "dataset.csv_invalid"
    assert "sniffing" in caught.value.detail


@pytest.mark.parametrize(
    "text",
    ["a;b;c\n1;2;3\n4;5;6\n", "a\tb\tc\n1\t2\t3\n4\t5\t6\n", "a|b|c\n1|2|3\n4|5|6\n"],
    ids=["semicolon", "tab", "pipe"],
)
def test_files_with_other_separators_still_import(tmp_path: Path, text: str) -> None:
    csv = tmp_path / "a.csv"
    csv.write_text(text, encoding="utf-8")

    result = convert(csv, tmp_path)

    assert [c["name"] for c in result.columns] == ["a", "b", "c"]
    assert result.rows == 2


def test_a_genuine_single_column_file_still_imports(tmp_path: Path) -> None:
    csv = tmp_path / "a.csv"
    csv.write_text("temperature\n20.5\n21.0\n19.8\n", encoding="utf-8")

    result = convert(csv, tmp_path)

    assert [c["name"] for c in result.columns] == ["temperature"]
    assert result.rows == 3


def test_a_header_without_rows_is_rejected_and_leaves_nothing(tmp_path: Path) -> None:
    csv = tmp_path / "a.csv"
    csv.write_text("a,b,c\n", encoding="utf-8")

    with pytest.raises(CsvInvalid) as caught:
        convert(csv, tmp_path)

    assert caught.value.code == "dataset.no_rows"
    assert not (tmp_path / "out" / "data.parquet").exists()


@pytest.mark.parametrize(
    "text",
    [
        "a,b,c\n1,2,3\n4,5,6,7,8\n9,9,9\n",
        "a,b,c\n1,2,3\n4,5\n6,7,8\n",
        # DuckDB's sniffer settles on the widest later row and silently drops the rest
        "a,b,c\n1,2,3\n4,5\n6,7,8,9,10\n",
    ],
    ids=["row_too_long", "row_too_short", "sniffer_drops_rows"],
)
def test_rows_that_disagree_about_the_columns_are_refused_not_misread(
    tmp_path: Path, text: str
) -> None:
    """Unchecked, DuckDB "succeeds" with one column named "a,b,c" and the user gets garbage."""
    csv = tmp_path / "a.csv"
    csv.write_text(text, encoding="utf-8")

    with pytest.raises(CsvInvalid) as caught:
        convert(csv, tmp_path)

    assert caught.value.code == "dataset.csv_invalid"
    assert caught.value.detail
    assert not (tmp_path / "out" / "data.parquet").exists()
    assert not (tmp_path / "out" / "data.parquet.part").exists()


def test_quoted_fields_that_span_lines_do_not_trip_the_lost_rows_check(tmp_path: Path) -> None:
    csv = tmp_path / "a.csv"
    csv.write_text('id,note\n1,"line one\nline two"\n2,"x\ny"\n3,plain\n', encoding="utf-8")

    result = convert(csv, tmp_path)

    assert result.rows == 3


def test_a_missing_file_is_a_clean_error(tmp_path: Path) -> None:
    with pytest.raises(CsvInvalid) as caught:
        convert(tmp_path / "nope.csv", tmp_path)

    assert caught.value.code == "dataset.csv_invalid"


def make_big_csv(path: Path, rows: int) -> None:
    con = duckdb.connect()
    try:
        sql = f"""COPY (
                SELECT i AS id, i % 97 AS bucket, random() AS x, 'row-' || i AS label,
                       DATE '2026-01-01' + CAST(i % 365 AS INTEGER) AS day
                FROM range({rows}) t(i)
            ) TO '{path.as_posix()}' (FORMAT csv, HEADER)"""  # noqa: S608 - fixed test data
        con.execute(sql)
    finally:
        con.close()


def test_a_large_file_converts_inside_a_small_memory_limit(tmp_path: Path) -> None:
    csv = tmp_path / "big.csv"
    make_big_csv(csv, 1_500_000)  # about 100 MB of CSV

    result = convert(csv, tmp_path, memory_limit="256MB", threads=2)

    assert result.rows == 1_500_000
    assert result.size_bytes < csv.stat().st_size  # Parquet is smaller than the CSV
    assert read(
        tmp_path / "out" / "data.parquet", "SELECT max(id), count(DISTINCT bucket) FROM $FILE"
    ) == [(1_499_999, 97)]


def test_rows_keep_the_order_they_have_in_the_csv(tmp_path: Path) -> None:
    """Factory logs are usually in time order. Reading the file in parallel must not shuffle it
    (with insertion order off, DuckDB wrote whole chunks in whatever order the threads finished)."""
    csv = tmp_path / "big.csv"
    make_big_csv(csv, 1_500_000)

    convert(csv, tmp_path, memory_limit="512MB", threads=4)

    out_of_place = read(
        tmp_path / "out" / "data.parquet",
        "SELECT count(*) FROM (SELECT id - lag(id) OVER (ORDER BY file_row_number) AS step "
        "FROM read_parquet($FILE, file_row_number=true)) WHERE step <> 1",
    )
    assert out_of_place == [(0,)]


def test_conversion_stops_when_asked_and_cleans_up(tmp_path: Path) -> None:
    csv = tmp_path / "big.csv"
    make_big_csv(csv, 3_000_000)

    with pytest.raises(Cancelled):
        convert(csv, tmp_path, should_stop=lambda: True, poll_seconds=0.01)

    assert not (tmp_path / "out" / "data.parquet").exists()
    assert not (tmp_path / "out" / "data.parquet.part").exists()


def test_progress_is_reported_as_a_fraction(tmp_path: Path) -> None:
    csv = tmp_path / "big.csv"
    make_big_csv(csv, 3_000_000)
    seen: list[float] = []

    convert(csv, tmp_path, on_progress=seen.append, poll_seconds=0.01)

    assert all(0.0 <= value <= 1.0 for value in seen)
