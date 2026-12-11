import json
import threading
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import insert, select

from mltp.access.tables import projects
from mltp.jobs.service import JobService
from mltp.jobs.worker import Worker
from mltp.main import create_app
from mltp.settings import Settings

RANK = {"queued": 0, "running": 1, "succeeded": 2, "failed": 2, "cancelled": 2}


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    settings = Settings(
        data_dir=tmp_path / "data",
        frontend_dir=tmp_path / "none",
        sse_poll_seconds=0.03,
    )
    with TestClient(create_app(settings)) as client:
        yield client


def service_of(client: TestClient) -> JobService:
    return client.app.state.job_service  # type: ignore[no-any-return,attr-defined]


def pid(client: TestClient) -> int:
    """Id of a project for the jobs of a test, created on first use."""
    engine = client.app.state.engine  # type: ignore[attr-defined]
    with engine.begin() as conn:
        found = conn.execute(select(projects.c.id)).scalar_one_or_none()
        if found is not None:
            return int(found)
        key = conn.execute(
            insert(projects).values(name="P", name_key="p", created_at=datetime.now(UTC))
        ).inserted_primary_key
    return int(key[0])


def parse_sse(lines: Iterator[str]) -> list[tuple[str, dict[str, Any]]]:
    events: list[tuple[str, dict[str, Any]]] = []
    name = ""
    for line in lines:
        if line.startswith("event:"):
            name = line.removeprefix("event:").strip()
        elif line.startswith("data:"):
            events.append((name, json.loads(line.removeprefix("data:").strip())))
    return events


def test_create_a_job(client: TestClient) -> None:
    response = client.post(
        "/api/jobs", json={"project_id": pid(client), "type": "sleep", "params": {"seconds": 1}}
    )

    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "queued"
    assert body["type"] == "sleep"
    assert body["progress"] == 0
    assert body["created_at"].endswith("Z") or "+00:00" in body["created_at"]


def test_unknown_type_is_a_coded_error(client: TestClient) -> None:
    response = client.post("/api/jobs", json={"project_id": pid(client), "type": "nope"})

    assert response.status_code == 422
    assert response.json() == {"code": "job.unknown_type", "params": {"type": "nope"}}


def test_invalid_params_are_a_coded_error(client: TestClient) -> None:
    response = client.post(
        "/api/jobs", json={"project_id": pid(client), "type": "sleep", "params": {"seconds": -1}}
    )

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "job.invalid_params"
    assert body["params"]["errors"][0]["loc"] == ["seconds"]


def test_get_list_and_summary(client: TestClient) -> None:
    first = client.post("/api/jobs", json={"project_id": pid(client), "type": "sleep"}).json()["id"]
    client.post("/api/jobs", json={"project_id": pid(client), "type": "sleep"})

    assert client.get(f"/api/jobs/{first}").json()["id"] == first
    listing = client.get("/api/jobs").json()
    assert listing["total"] == 2
    assert [j["id"] for j in listing["items"]] == [first + 1, first]
    assert client.get("/api/jobs?status=queued&limit=1").json()["total"] == 2
    assert client.get("/api/jobs?status=running").json()["total"] == 0
    assert client.get("/api/jobs/summary").json() == {
        "queued": 2,
        "running": 0,
        "succeeded": 0,
        "failed": 0,
        "cancelled": 0,
    }


def test_missing_job_and_bad_filters(client: TestClient) -> None:
    assert client.get("/api/jobs/999").json()["code"] == "job.not_found"
    assert client.get("/api/jobs/999").status_code == 404
    assert client.get("/api/jobs?status=weird").status_code == 422
    assert client.get("/api/jobs?limit=0").status_code == 422


def test_cancel_queued_running_and_finished(client: TestClient) -> None:
    service = service_of(client)
    queued = client.post("/api/jobs", json={"project_id": pid(client), "type": "sleep"}).json()[
        "id"
    ]
    assert client.post(f"/api/jobs/{queued}/cancel").json()["status"] == "cancelled"
    assert client.post(f"/api/jobs/{queued}/cancel").status_code == 409
    assert client.post(f"/api/jobs/{queued}/cancel").json()["code"] == "job.not_cancellable"

    running = client.post("/api/jobs", json={"project_id": pid(client), "type": "sleep"}).json()[
        "id"
    ]
    service.claim(limit=1)
    body = client.post(f"/api/jobs/{running}/cancel").json()
    assert body["status"] == "running"
    assert body["cancel_requested"] is True

    assert client.post("/api/jobs/999/cancel").status_code == 404


def test_events_for_a_missing_job_are_404(client: TestClient) -> None:
    assert client.get("/api/jobs/999/events").status_code == 404


def test_events_arrive_in_order_and_end_when_the_job_finishes(client: TestClient) -> None:
    job_id = client.post(
        "/api/jobs",
        json={"project_id": pid(client), "type": "sleep", "params": {"seconds": 0.6, "steps": 6}},
    ).json()["id"]
    stop = threading.Event()
    worker = Worker(service_of(client), max_concurrent=1, poll_seconds=0.02)
    thread = threading.Thread(target=worker.run_forever, args=(stop,))
    thread.start()
    try:
        with client.stream("GET", f"/api/jobs/{job_id}/events") as response:
            assert response.headers["content-type"].startswith("text/event-stream")
            events = parse_sse(response.iter_lines())
    finally:
        stop.set()
        thread.join(timeout=5)

    names = [name for name, _ in events]
    assert names[-1] == "end"
    jobs = [data for name, data in events if name == "job"]
    versions = [j["version"] for j in jobs]
    assert versions == sorted(set(versions)), "versions must only increase"
    ranks = [RANK[j["status"]] for j in jobs]
    assert ranks == sorted(ranks), "status must never move backwards"
    progress = [j["progress"] for j in jobs]
    assert progress == sorted(progress)
    assert jobs[-1]["status"] == "succeeded"
    assert jobs[-1]["progress"] == 1.0
    assert len(jobs) >= 3  # saw it change, not just the end


def test_a_finished_job_streams_one_snapshot_then_ends(client: TestClient) -> None:
    service = service_of(client)
    job_id = client.post("/api/jobs", json={"project_id": pid(client), "type": "sleep"}).json()[
        "id"
    ]
    service.cancel(job_id)

    with client.stream("GET", f"/api/jobs/{job_id}/events") as response:
        events = parse_sse(response.iter_lines())

    assert [name for name, _ in events] == ["job", "end"]
    assert events[0][1]["status"] == "cancelled"


def test_a_job_survives_a_server_restart(tmp_path: Path) -> None:
    settings = Settings(data_dir=tmp_path / "data", frontend_dir=tmp_path / "none")
    with TestClient(create_app(settings)) as first:
        job_id = first.post("/api/jobs", json={"project_id": pid(first), "type": "sleep"}).json()[
            "id"
        ]

    with TestClient(create_app(settings)) as second:
        job = second.get(f"/api/jobs/{job_id}").json()

    assert job["status"] == "queued"


def test_a_job_needs_a_project_and_keeps_it(client: TestClient) -> None:
    refused = client.post("/api/jobs", json={"type": "sleep"})
    assert refused.status_code == 422
    assert refused.json()["code"] == "project.required"

    project = pid(client)
    job = client.post("/api/jobs", json={"project_id": project, "type": "sleep"}).json()
    assert job["project_id"] == project
    assert client.get(f"/api/jobs?project_id={project}").json()["total"] == 1
    assert client.get(f"/api/jobs?project_id={project + 1}").json()["total"] == 0


def test_project_filter_of_the_service(client: TestClient) -> None:
    service = service_of(client)
    a = service.enqueue("sleep", {}, project_id=pid(client))
    service.enqueue("sleep", {})

    items, total = service.list_jobs(project_ids=None)
    assert total == 2
    items, total = service.list_jobs(project_ids=set())
    assert (items, total) == ([], 0)
    items, total = service.list_jobs(project_ids={pid(client)})
    assert [i["id"] for i in items] == [a]
    assert service.summary(set())["queued"] == 0
    assert service.summary({pid(client)})["queued"] == 1
    assert service.summary(None)["queued"] == 2
