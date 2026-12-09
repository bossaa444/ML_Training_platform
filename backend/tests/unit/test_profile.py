import math
import statistics
from pathlib import Path

import duckdb
import pytest

from mltp.datasets.profile import ProfileCancelled, compute_profile

N = 1000


@pytest.fixture
def parquet(tmp_path: Path) -> Path:
    path = tmp_path / "data.parquet"
    con = duckdb.connect()
    con.execute(
        "COPY (SELECT i AS id, "
        "  CASE WHEN i % 4 = 0 THEN NULL ELSE (i * 7 % 101) * 0.5 END AS temp, "
        "  (i * 2 + (i % 5)) AS twice, "
        "  7 AS constant, "
        "  CASE WHEN i % 3 = 0 THEN 'a' WHEN i % 3 = 1 THEN 'b' ELSE NULL END AS grade, "
        "  DATE '2026-01-01' + CAST(i % 30 AS INTEGER) AS day, "
        "  (i % 2 = 0) AS flag "
        f"FROM range(1, {N + 1}) t(i)) TO '{path.as_posix()}' (FORMAT parquet)"
    )
    con.close()
    return path


COLUMNS = [
    {"name": "id", "type": "BIGINT"},
    {"name": "temp", "type": "DOUBLE"},
    {"name": "twice", "type": "BIGINT"},
    {"name": "constant", "type": "INTEGER"},
    {"name": "grade", "type": "VARCHAR"},
    {"name": "day", "type": "DATE"},
    {"name": "flag", "type": "BOOLEAN"},
]


def profile_of(parquet: Path, tmp_path: Path, **extra: object) -> dict:  # type: ignore[type-arg]
    return compute_profile(
        parquet,
        COLUMNS,
        memory_limit="256MB",
        threads=2,
        tmp_dir=tmp_path / "tmp",
        **extra,  # type: ignore[arg-type]
    )


def by_name(profile: dict) -> dict:  # type: ignore[type-arg]
    return {c["name"]: c for c in profile["columns"]}


def test_numeric_statistics_match_the_standard_library(parquet: Path, tmp_path: Path) -> None:
    profile = profile_of(parquet, tmp_path)
    temp = by_name(profile)["temp"]
    values = [(i * 7 % 101) * 0.5 for i in range(1, N + 1) if i % 4 != 0]

    assert profile["rows"] == N
    assert temp["count"] == len(values)
    assert temp["nulls"] == N - len(values)
    assert temp["null_ratio"] == pytest.approx((N - len(values)) / N)
    assert temp["min"] == min(values)
    assert temp["max"] == max(values)
    assert temp["mean"] == pytest.approx(statistics.fmean(values))
    assert temp["std"] == pytest.approx(statistics.stdev(values))
    q1, med, q3 = statistics.quantiles(values, n=4)
    assert temp["median"] == pytest.approx(med, abs=1.0)  # approx_quantile is an estimate
    assert temp["q25"] == pytest.approx(q1, abs=2.0)
    assert temp["q75"] == pytest.approx(q3, abs=2.0)


def test_with_a_known_row_count_the_figures_are_exact(parquet: Path, tmp_path: Path) -> None:
    profile = profile_of(parquet, tmp_path, rows_hint=N)
    temp = by_name(profile)["temp"]
    values = [(i * 7 % 101) * 0.5 for i in range(1, N + 1) if i % 4 != 0]
    q1, med, q3 = statistics.quantiles(values, n=4, method="inclusive")

    assert profile["exact"] is True
    assert by_name(profile)["id"]["distinct"] == N
    assert temp["distinct"] == len(set(values))
    assert (temp["q25"], temp["median"], temp["q75"]) == pytest.approx((q1, med, q3))


def test_a_huge_row_count_falls_back_to_estimates(parquet: Path, tmp_path: Path) -> None:
    assert profile_of(parquet, tmp_path, rows_hint=50_000_000)["exact"] is False
    assert profile_of(parquet, tmp_path)["exact"] is False


def test_histogram_counts_every_non_null_value(parquet: Path, tmp_path: Path) -> None:
    temp = by_name(profile_of(parquet, tmp_path))["temp"]
    histogram = temp["histogram"]

    assert sum(histogram["counts"]) == temp["count"]
    assert len(histogram["counts"]) == 20
    assert len(histogram["edges"]) == 21
    assert histogram["edges"][0] == temp["min"]
    assert histogram["edges"][-1] == pytest.approx(temp["max"])


def test_a_constant_column_has_one_bin(parquet: Path, tmp_path: Path) -> None:
    constant = by_name(profile_of(parquet, tmp_path))["constant"]

    assert constant["distinct"] == 1
    assert constant["histogram"]["counts"] == [N]


def test_text_columns_list_their_most_common_values(parquet: Path, tmp_path: Path) -> None:
    grade = by_name(profile_of(parquet, tmp_path))["grade"]

    assert grade["kind"] == "text"
    assert grade["distinct"] == 2
    assert {t["value"]: t["count"] for t in grade["top"]} == {"a": 333, "b": 334}
    assert grade["nulls"] == 333


def test_dates_report_their_range_and_booleans_their_counts(parquet: Path, tmp_path: Path) -> None:
    columns = by_name(profile_of(parquet, tmp_path))

    assert columns["day"]["kind"] == "temporal"
    assert columns["day"]["min"] == "2026-01-01"
    assert columns["day"]["max"] == "2026-01-30"
    assert columns["flag"]["kind"] == "boolean"
    assert {t["value"]: t["count"] for t in columns["flag"]["top"]} == {"true": 500, "false": 500}


def test_correlation_matches_a_hand_computed_value(parquet: Path, tmp_path: Path) -> None:
    correlation = profile_of(parquet, tmp_path)["correlation"]

    names = correlation["columns"]
    assert "constant" not in names  # no variation, so no correlation to report
    matrix = correlation["matrix"]
    i, j = names.index("id"), names.index("twice")
    xs = list(range(1, N + 1))
    ys = [i * 2 + (i % 5) for i in xs]
    expected = statistics.correlation(xs, ys)
    assert matrix[i][j] == pytest.approx(expected)
    assert matrix[j][i] == matrix[i][j]
    assert matrix[i][i] == 1.0


def test_nan_and_infinity_do_not_poison_the_statistics(tmp_path: Path) -> None:
    path = tmp_path / "t.parquet"
    con = duckdb.connect()
    con.execute(
        "COPY (SELECT x FROM (VALUES (1.0::DOUBLE), (3.0), ('nan'::DOUBLE), ('inf'::DOUBLE)) t(x)) "
        f"TO '{path.as_posix()}' (FORMAT parquet)"
    )
    con.close()

    profile = compute_profile(
        path,
        [{"name": "x", "type": "DOUBLE"}],
        memory_limit="256MB",
        threads=1,
        tmp_dir=tmp_path / "tmp",
    )
    x = profile["columns"][0]

    assert x["min"] == 1.0
    assert x["max"] == 3.0
    assert x["mean"] == 2.0
    assert all(math.isfinite(e) for e in x["histogram"]["edges"])


def test_an_all_null_column_does_not_break_the_profile(tmp_path: Path) -> None:
    path = tmp_path / "t.parquet"
    con = duckdb.connect()
    con.execute(
        "COPY (SELECT NULL::DOUBLE AS x, i AS y FROM range(5) t(i)) "
        f"TO '{path.as_posix()}' (FORMAT parquet)"
    )
    con.close()

    profile = compute_profile(
        path,
        [{"name": "x", "type": "DOUBLE"}, {"name": "y", "type": "BIGINT"}],
        memory_limit="256MB",
        threads=1,
        tmp_dir=tmp_path / "tmp",
    )

    x = profile["columns"][0]
    assert x["count"] == 0
    assert x["min"] is None
    assert "histogram" not in x


def test_progress_is_reported_and_a_stop_request_cancels(parquet: Path, tmp_path: Path) -> None:
    seen: list[float] = []
    profile_of(parquet, tmp_path, on_progress=seen.append)
    assert seen[-1] == 1.0
    assert seen == sorted(seen)

    with pytest.raises(ProfileCancelled):
        profile_of(parquet, tmp_path, should_stop=lambda: True)


def test_profile_of_a_million_rows_is_quick(tmp_path: Path) -> None:
    import time

    path = tmp_path / "big.parquet"
    con = duckdb.connect()
    con.execute(
        "COPY (SELECT i AS a, random() AS b, (i % 1000) AS c, 'k' || (i % 50) AS d "
        f"FROM range(1000000) t(i)) TO '{path.as_posix()}' (FORMAT parquet)"
    )
    con.close()

    started = time.monotonic()
    profile = compute_profile(
        path,
        [
            {"name": "a", "type": "BIGINT"},
            {"name": "b", "type": "DOUBLE"},
            {"name": "c", "type": "BIGINT"},
            {"name": "d", "type": "VARCHAR"},
        ],
        memory_limit="512MB",
        threads=2,
        tmp_dir=tmp_path / "tmp",
    )

    assert profile["rows"] == 1_000_000
    assert time.monotonic() - started < 20
