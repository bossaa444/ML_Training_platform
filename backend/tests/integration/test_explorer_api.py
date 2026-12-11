import json
import time
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from conftest import project_of
from mltp.jobs.service import JobService
from mltp.jobs.worker import Worker
from mltp.main import create_app
from mltp.settings import Settings

CSV = "id,name,score\n" + "".join(f"{i},item {i},{i * 1.5}\n" for i in range(1, 201))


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
    service: JobService = client.app.state.job_service  # type: ignore[attr-defined]
    worker = Worker(service, max_concurrent=1, poll_seconds=0.01, settings=settings)
    # Jobs run on pool threads; wait until nothing is queued or running.
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        worker.run_once()
        summary = service.summary()
        if summary["queued"] == 0 and summary["running"] == 0:
            return
        time.sleep(0.02)
    raise AssertionError("jobs did not finish")


def imported(client: TestClient, settings: Settings, text: str = CSV) -> int:
    response = client.post(
        "/api/datasets/upload",
        params={"filename": "d.csv", "project_id": project_of(client)},
        content=text.encode(),
    )
    assert response.status_code == 202
    run_jobs(client, settings)
    return int(response.json()["dataset_id"])


def rows(client: TestClient, dataset_id: int, **params: Any) -> Any:
    return client.get(f"/api/datasets/{dataset_id}/versions/1/rows", params=params)


def test_rows_come_back_in_pages_with_the_total(client: TestClient, settings: Settings) -> None:
    dataset_id = imported(client, settings)

    body = rows(client, dataset_id, offset=10, limit=5).json()

    assert body["columns"] == ["id", "name", "score"]
    assert body["total"] == 200
    assert [r[0] for r in body["rows"]] == [11, 12, 13, 14, 15]


def test_sort_and_filter_through_the_api(client: TestClient, settings: Settings) -> None:
    dataset_id = imported(client, settings)
    flt = json.dumps([{"column": "id", "op": "gt", "value": "195"}])

    body = rows(client, dataset_id, sort="id", desc="true", filters=flt, limit=10).json()

    assert body["total"] == 5
    assert [r[0] for r in body["rows"]] == [200, 199, 198, 197, 196]


@pytest.mark.parametrize(
    "params",
    [
        {"filters": "not json"},
        {"filters": json.dumps([{"column": "nope", "op": "eq", "value": "1"}])},
        {"filters": json.dumps([{"column": "id", "op": "eq", "value": "x'; DROP TABLE a;--"}])},
        {"filters": json.dumps([{"column": "id", "op": "like", "value": "1"}])},
        {"sort": "nope"},
    ],
    ids=["malformed", "unknown_column", "bad_value", "unknown_op", "unknown_sort"],
)
def test_bad_requests_are_refused_with_a_code(
    client: TestClient, settings: Settings, params: dict[str, str]
) -> None:
    dataset_id = imported(client, settings)

    response = rows(client, dataset_id, **params)

    assert response.status_code == 422
    assert response.json()["code"] in ("dataset.filter_invalid", "dataset.sort_invalid")


def test_unknown_or_unready_versions_are_reported(client: TestClient, settings: Settings) -> None:
    assert rows(client, 999).status_code == 404

    created = client.post(
        "/api/datasets/upload",
        params={"filename": "d.csv", "project_id": project_of(client)},
        content=CSV.encode(),
    ).json()
    pending = rows(client, created["dataset_id"])  # the worker has not run yet
    assert pending.status_code == 409
    assert pending.json()["code"] == "dataset.not_ready"


def test_the_profile_is_computed_after_the_import(client: TestClient, settings: Settings) -> None:
    created = client.post(
        "/api/datasets/upload",
        params={"filename": "d.csv", "project_id": project_of(client)},
        content=CSV.encode(),
    ).json()
    dataset_id = created["dataset_id"]
    before = client.get(f"/api/datasets/{dataset_id}/versions/1/profile").json()
    assert before["status"] == "none"

    run_jobs(client, settings)

    state = client.get(f"/api/datasets/{dataset_id}/versions/1/profile").json()
    assert state["status"] == "ready"
    profile = state["profile"]
    assert profile["rows"] == 200
    score = next(c for c in profile["columns"] if c["name"] == "score")
    assert score["max"] == 300.0
    assert score["mean"] == pytest.approx(150.75)


def test_a_failed_profile_can_be_started_again(client: TestClient, settings: Settings) -> None:
    dataset_id = imported(client, settings)
    service = client.app.state.dataset_service  # type: ignore[attr-defined]
    version = service.find_version(dataset_id, 1)
    # Simulate a version imported before profiles existed.
    with service.engine.begin() as conn:
        conn.exec_driver_sql(
            "UPDATE dataset_versions SET profile = NULL, profile_job_id = NULL WHERE id = ?",
            (version["id"],),
        )
    assert client.get(f"/api/datasets/{dataset_id}/versions/1/profile").json()["status"] == "none"

    started = client.post(f"/api/datasets/{dataset_id}/versions/1/profile")
    assert started.status_code == 202
    assert started.json()["status"] == "processing"
    run_jobs(client, settings)

    assert client.get(f"/api/datasets/{dataset_id}/versions/1/profile").json()["status"] == "ready"


def test_listing_does_not_carry_the_profile(client: TestClient, settings: Settings) -> None:
    imported(client, settings)

    item = client.get("/api/datasets").json()["items"][0]["latest"]

    assert "profile" not in item
