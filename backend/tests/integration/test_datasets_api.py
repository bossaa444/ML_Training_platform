from collections.abc import Iterator
from pathlib import Path
from typing import Any

import duckdb
import pytest
from fastapi.testclient import TestClient

from conftest import project_of
from mltp.jobs.service import JobService
from mltp.jobs.worker import Worker
from mltp.main import create_app
from mltp.settings import Settings

# One header and several data rows, repeated so the sample is long enough to detect reliably.
# Every repeat adds a header line, so the data row count is stated explicitly below.
THAI_BODY = "สมชาย,30,กรุงเทพ\nสมหญิง,25,เชียงใหม่\nวิชัย,41,ขอนแก่น\n"
THAI_ROWS = 60
THAI = "ชื่อ,อายุ,เมือง\n" + THAI_BODY * (THAI_ROWS // 3)
CHINESE_BODY = "张三,30,北京\n李四,25,上海\n王五,41,广州\n赵六,38,深圳\n"
CHINESE_ROWS = 40
CHINESE = "姓名,年龄,城市\n" + CHINESE_BODY * (CHINESE_ROWS // 4)
ENGLISH = "id,name,score\n1,ann,1.5\n2,bob,2.5\n3,cy,3.5\n"


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        data_dir=tmp_path / "data",
        frontend_dir=tmp_path / "none",
        duckdb_memory_limit="512MB",
        duckdb_threads=2,
    )


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as client:
        yield client


def run_jobs(client: TestClient, settings: Settings) -> None:
    """Do what the worker process does, on this thread, until the queue is empty."""
    service: JobService = client.app.state.job_service  # type: ignore[attr-defined]
    worker = Worker(service, max_concurrent=1, poll_seconds=0.01, settings=settings)
    while worker.run_once():
        pass


def upload(client: TestClient, content: bytes, name: str = "data.csv", **query: str) -> Any:
    params = {"filename": name, "project_id": project_of(client), **query}
    return client.post("/api/datasets/upload", params=params, content=content)


def parquet_rows(settings: Settings, dataset_id: int, sql: str) -> list[tuple[Any, ...]]:
    path = settings.datasets_dir / str(dataset_id) / "v1" / "data.parquet"
    con = duckdb.connect()
    try:
        return con.execute(sql.replace("$FILE", f"'{path.as_posix()}'")).fetchall()
    finally:
        con.close()


def only_version(client: TestClient, dataset_id: int) -> dict[str, Any]:
    return client.get(f"/api/datasets/{dataset_id}").json()["versions"][0]  # type: ignore[no-any-return]


# ---- the happy path -----------------------------------------------------------------------


def test_upload_is_accepted_and_the_worker_makes_it_ready(
    client: TestClient, settings: Settings
) -> None:
    response = upload(client, ENGLISH.encode(), "Weld Results.CSV")

    assert response.status_code == 202
    ids = response.json()
    assert set(ids) == {"dataset_id", "version_id", "job_id"}

    before = only_version(client, ids["dataset_id"])
    assert before["status"] == "processing"
    assert before["job"]["status"] == "queued"
    assert before["rows"] is None

    run_jobs(client, settings)

    after = only_version(client, ids["dataset_id"])
    assert after["status"] == "ready"
    assert after["rows"] == 3
    assert [c["name"] for c in after["columns"]] == ["id", "name", "score"]
    assert after["encoding"] == "utf-8"
    assert after["types_inferred"] is True
    assert after["warnings"] == []
    assert after["size_bytes"] > 0
    assert after["original_filename"] == "Weld Results.CSV"
    assert client.get(f"/api/jobs/{ids['job_id']}").json()["status"] == "succeeded"


def test_the_uploaded_copy_is_deleted_once_converted(
    client: TestClient, settings: Settings
) -> None:
    upload(client, ENGLISH.encode())
    assert len(list(settings.uploads_dir.iterdir())) == 1

    run_jobs(client, settings)

    assert list(settings.uploads_dir.iterdir()) == []


def test_list_and_detail(client: TestClient, settings: Settings) -> None:
    first = upload(client, ENGLISH.encode(), "first.csv").json()["dataset_id"]
    second = upload(client, ENGLISH.encode(), "second.csv").json()["dataset_id"]
    run_jobs(client, settings)

    listing = client.get("/api/datasets").json()

    assert listing["total"] == 2
    assert [d["id"] for d in listing["items"]] == [second, first]  # newest first
    assert listing["items"][0]["name"] == "second"
    assert listing["items"][0]["latest"]["status"] == "ready"
    assert client.get(f"/api/datasets/{first}").json()["versions"][0]["version"] == 1
    assert client.get("/api/datasets?limit=1").json()["items"][0]["id"] == second


def test_unknown_dataset_is_a_coded_404(client: TestClient) -> None:
    response = client.get("/api/datasets/999")

    assert response.status_code == 404
    assert response.json()["code"] == "dataset.not_found"


# ---- encodings ----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("text", "data_rows", "encoding", "expected"),
    [
        (THAI, THAI_ROWS, "utf-8", "utf-8"),
        (THAI, THAI_ROWS, "cp874", "cp874"),
        (CHINESE, CHINESE_ROWS, "gb18030", "gb18030"),
        (THAI, THAI_ROWS, "utf-16", "utf-16"),
    ],
)
def test_thai_and_chinese_files_keep_their_text(
    client: TestClient,
    settings: Settings,
    text: str,
    data_rows: int,
    encoding: str,
    expected: str,
) -> None:
    dataset_id = upload(client, text.encode(encoding)).json()["dataset_id"]

    run_jobs(client, settings)

    version = only_version(client, dataset_id)
    assert version["status"] == "ready", version
    assert version["encoding"] == expected
    assert version["rows"] == data_rows
    header = text.splitlines()[0].split(",")
    assert [c["name"] for c in version["columns"]] == header
    first_row = text.splitlines()[1].split(",")
    quoted = ", ".join(f'"{name}"' for name in header)
    rows = parquet_rows(settings, dataset_id, f"SELECT {quoted} FROM $FILE LIMIT 1")  # noqa: S608
    assert [str(v) for v in rows[0]] == first_row


def test_the_user_can_override_a_wrong_guess(client: TestClient, settings: Settings) -> None:
    dataset_id = upload(client, THAI.encode("cp874"), encoding="cp874").json()["dataset_id"]

    run_jobs(client, settings)

    assert only_version(client, dataset_id)["encoding"] == "cp874"


def test_undecodable_bytes_are_replaced_and_the_user_is_warned(
    client: TestClient, settings: Settings
) -> None:
    data = b"a,b\n1,x\n2,\xdb\n3,y\n"  # 0xdb is unassigned in cp874
    dataset_id = upload(client, data, encoding="cp874").json()["dataset_id"]

    run_jobs(client, settings)

    version = only_version(client, dataset_id)
    assert version["status"] == "ready"
    assert "dataset.encoding_replaced" in version["warnings"]
    assert version["rows"] == 3


def test_the_user_is_warned_when_types_could_not_be_inferred(
    client: TestClient, settings: Settings, monkeypatch: pytest.MonkeyPatch
) -> None:
    """DuckDB 2 rarely needs the text fallback, so make the first attempt fail to reach it."""
    import duckdb

    import mltp.datasets.parquet as parquet

    real_copy = parquet._copy

    def first_attempt_fails(*args: Any, **kwargs: Any) -> None:
        if not kwargs["all_varchar"]:
            raise duckdb.ConversionException("Could not convert string 'N/A' to INT64")
        real_copy(*args, **kwargs)

    monkeypatch.setattr(parquet, "_copy", first_attempt_fails)
    dataset_id = upload(client, b"n,v\n1,2\n3,4\n").json()["dataset_id"]

    run_jobs(client, settings)

    version = only_version(client, dataset_id)
    assert version["status"] == "ready"
    assert version["types_inferred"] is False
    assert "dataset.types_not_inferred" in version["warnings"]
    assert {c["type"] for c in version["columns"]} == {"VARCHAR"}


# ---- refusals -----------------------------------------------------------------------------


def test_only_csv_files_are_accepted(client: TestClient) -> None:
    response = upload(client, b"a,b\n1,2\n", "data.xlsx")

    assert response.status_code == 415
    assert response.json()["code"] == "dataset.unsupported_type"


def test_a_binary_file_named_csv_is_refused_and_nothing_is_kept(
    client: TestClient, settings: Settings
) -> None:
    response = upload(client, b"PK\x03\x04\x00\x00\x00\x00binary", "data.csv")

    assert response.status_code == 415
    assert response.json()["code"] == "dataset.not_text"
    assert list(settings.uploads_dir.iterdir()) == []
    assert client.get("/api/datasets").json()["total"] == 0


def test_an_empty_file_is_refused(client: TestClient) -> None:
    response = upload(client, b"")

    assert response.status_code == 422
    assert response.json()["code"] == "dataset.empty"


def test_an_unknown_encoding_choice_is_refused(client: TestClient) -> None:
    response = upload(client, ENGLISH.encode(), encoding="klingon")

    assert response.status_code == 422
    assert response.json()["code"] == "dataset.invalid_encoding"


def test_a_missing_filename_is_refused(client: TestClient) -> None:
    assert client.post("/api/datasets/upload", content=b"a,b\n").status_code == 422


def test_an_upload_without_a_project_is_refused(client: TestClient) -> None:
    response = client.post("/api/datasets/upload", params={"filename": "a.csv"}, content=b"a,b\n")

    assert response.status_code == 422
    assert response.json()["code"] == "project.required"


def test_the_dataset_and_its_job_belong_to_the_project(client: TestClient, project: int) -> None:
    ids = upload(client, ENGLISH.encode(), project_id=str(project)).json()

    assert client.get(f"/api/datasets/{ids['dataset_id']}").json()["project_id"] == project
    assert client.get(f"/api/jobs/{ids['job_id']}").json()["project_id"] == project


def test_a_file_over_the_limit_is_refused_while_streaming(tmp_path: Path) -> None:
    small = Settings(data_dir=tmp_path / "d", frontend_dir=tmp_path / "none", max_upload_bytes=100)
    with TestClient(create_app(small)) as client:
        response = upload(client, b"a,b\n" + b"1,2\n" * 100)

        assert response.status_code == 413
        assert response.json() == {"code": "dataset.too_large", "params": {"limit_bytes": 100}}
        assert list(small.uploads_dir.iterdir()) == []


def test_a_declared_size_over_the_limit_is_refused_before_reading(tmp_path: Path) -> None:
    small = Settings(data_dir=tmp_path / "d", frontend_dir=tmp_path / "none", max_upload_bytes=100)
    with TestClient(create_app(small)) as client:
        response = client.post(
            "/api/datasets/upload",
            params={"filename": "a.csv", "project_id": project_of(client)},
            content=b"a,b\n1,2\n",
            headers={"content-length": "5000"},
        )

        assert response.status_code == 413


# ---- bad CSV files and dying workers ----------------------------------------------------------


def test_an_unreadable_csv_fails_clearly_and_cleans_up(
    client: TestClient, settings: Settings
) -> None:
    data = b"a,b,c\n1,2,3\n4,5,6,7,8\n9,9,9\n"  # a row with too many fields
    ids = upload(client, data).json()

    run_jobs(client, settings)

    version = only_version(client, ids["dataset_id"])
    assert version["status"] == "failed"
    assert version["error_code"] == "dataset.csv_invalid"
    assert version["error_detail"]
    job = client.get(f"/api/jobs/{ids['job_id']}").json()
    assert (job["status"], job["error_code"]) == ("failed", "dataset.csv_invalid")
    assert list(settings.uploads_dir.iterdir()) == []
    assert not (settings.datasets_dir / str(ids["dataset_id"]) / "v1" / "data.parquet").exists()


def test_a_header_only_file_is_reported_as_having_no_rows(
    client: TestClient, settings: Settings
) -> None:
    dataset_id = upload(client, b"a,b,c\n").json()["dataset_id"]

    run_jobs(client, settings)

    version = only_version(client, dataset_id)
    assert (version["status"], version["error_code"]) == ("failed", "dataset.no_rows")


def test_a_cancelled_import_is_reported_as_cancelled(
    client: TestClient, settings: Settings
) -> None:
    ids = upload(client, ENGLISH.encode()).json()
    assert client.post(f"/api/jobs/{ids['job_id']}/cancel").json()["status"] == "cancelled"

    run_jobs(client, settings)  # nothing to run: the job never started

    version = only_version(client, ids["dataset_id"])
    assert version["status"] == "cancelled"


def test_a_version_never_stays_processing_after_its_worker_died(
    client: TestClient, settings: Settings
) -> None:
    ids = upload(client, ENGLISH.encode()).json()
    service: JobService = client.app.state.job_service  # type: ignore[attr-defined]
    service.claim(limit=1)  # the job is "running", but its worker is about to be killed
    assert only_version(client, ids["dataset_id"])["status"] == "processing"

    service.recover_stale()  # what the next worker does on start

    version = only_version(client, ids["dataset_id"])
    assert version["status"] == "failed"
    assert version["error_code"] == "job.worker_restarted"


def test_the_import_job_reports_progress_and_a_log(client: TestClient, settings: Settings) -> None:
    ids = upload(client, THAI.encode("cp874")).json()

    run_jobs(client, settings)

    job = client.get(f"/api/jobs/{ids['job_id']}").json()
    assert job["status"] == "succeeded"
    assert job["progress"] == 1.0
    assert "encoding: cp874" in job["log"]
    assert job["result"]["rows"] == THAI_ROWS
