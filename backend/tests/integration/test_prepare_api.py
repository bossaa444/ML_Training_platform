import time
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

CSV = "id,name,temp\n" + "".join(
    f"{i},{'' if i % 5 == 0 else 'item ' + str(i % 4)},{'' if i % 3 == 0 else i * 1.5}\n"
    for i in range(1, 61)
)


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
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        worker.run_once()
        summary = service.summary()
        if summary["queued"] == 0 and summary["running"] == 0:
            return
        time.sleep(0.02)
    raise AssertionError("jobs did not finish")


def imported(client: TestClient, settings: Settings) -> int:
    response = client.post(
        "/api/datasets/upload",
        params={"filename": "d.csv", "project_id": project_of(client)},
        content=CSV.encode(),
    )
    assert response.status_code == 202
    run_jobs(client, settings)
    return int(response.json()["dataset_id"])


STEPS: list[dict[str, Any]] = [
    {"op": "fill_missing", "column": "temp", "method": "value", "value": "0"},
    {"op": "filter", "conditions": [{"column": "name", "op": "not_null"}]},
    {"op": "formula", "name": "double", "expression": "temp * 2"},
]


def versions(client: TestClient, dataset_id: int) -> list[dict[str, Any]]:
    return client.get(f"/api/datasets/{dataset_id}").json()["versions"]  # type: ignore[no-any-return]


def rows_of(client: TestClient, dataset_id: int, version: int) -> list[list[Any]]:
    url = f"/api/datasets/{dataset_id}/versions/{version}/rows"
    return client.get(url, params={"limit": 500}).json()["rows"]  # type: ignore[no-any-return]


def prepare(
    client: TestClient, dataset_id: int, steps: list[dict[str, Any]], version: int = 1
) -> Any:
    return client.post(
        f"/api/datasets/{dataset_id}/versions/{version}/prepare", json={"recipe": {"steps": steps}}
    )


def test_preview_shows_rows_totals_and_the_columns_after_each_step(
    client: TestClient, settings: Settings
) -> None:
    dataset_id = imported(client, settings)

    body = client.post(
        f"/api/datasets/{dataset_id}/versions/1/prepare/preview",
        json={"recipe": {"steps": STEPS}, "upto": 2},
    ).json()

    assert body["problem"] is None
    assert body["shown_after"] == 2
    assert body["total"] == 48  # 60 rows, 12 with an empty name
    assert [c["name"] for c in body["columns"]] == ["id", "name", "temp"]
    assert [len(s) for s in body["schemas"]] == [3, 3, 3, 4]


def test_preview_reports_the_broken_step(client: TestClient, settings: Settings) -> None:
    dataset_id = imported(client, settings)
    steps = [*STEPS[:1], {"op": "drop_columns", "columns": ["nope"]}]

    body = client.post(
        f"/api/datasets/{dataset_id}/versions/1/prepare/preview", json={"recipe": {"steps": steps}}
    ).json()

    assert body["problem"] == {"step": 1, "reason": "unknown_column", "detail": "nope"}
    assert body["shown_after"] == 1


def test_saving_makes_a_new_version_and_leaves_the_old_one_alone(
    client: TestClient, settings: Settings
) -> None:
    dataset_id = imported(client, settings)
    before = rows_of(client, dataset_id, 1)

    response = prepare(client, dataset_id, STEPS)

    assert response.status_code == 202
    saved = response.json()
    assert saved["version"] == 2
    pending = versions(client, dataset_id)[0]
    assert (pending["version"], pending["status"], pending["source_version"]) == (
        2,
        "processing",
        1,
    )

    run_jobs(client, settings)

    new, old = versions(client, dataset_id)[0], versions(client, dataset_id)[1]
    assert new["status"] == "ready"
    assert new["rows"] == 48
    assert [c["name"] for c in new["columns"]] == ["id", "name", "temp", "double"]
    assert len(new["recipe"]["steps"]) == 3
    assert old["status"] == "ready"
    assert old["rows"] == 60
    assert rows_of(client, dataset_id, 1) == before  # version 1 is untouched
    assert rows_of(client, dataset_id, 2)[0] == [1, "item 1", 1.5, 3.0]


def test_a_new_version_gets_its_own_profile(client: TestClient, settings: Settings) -> None:
    dataset_id = imported(client, settings)
    prepare(client, dataset_id, STEPS)
    run_jobs(client, settings)

    state = client.get(f"/api/datasets/{dataset_id}/versions/2/profile").json()

    assert state["status"] == "ready"
    assert state["profile"]["rows"] == 48


def test_the_same_recipe_twice_gives_the_same_data(client: TestClient, settings: Settings) -> None:
    dataset_id = imported(client, settings)
    prepare(client, dataset_id, STEPS)
    prepare(client, dataset_id, STEPS)
    run_jobs(client, settings)

    assert [v["version"] for v in versions(client, dataset_id)] == [3, 2, 1]
    assert rows_of(client, dataset_id, 2) == rows_of(client, dataset_id, 3)


def test_a_recipe_can_start_from_a_later_version(client: TestClient, settings: Settings) -> None:
    dataset_id = imported(client, settings)
    prepare(client, dataset_id, STEPS)
    run_jobs(client, settings)

    response = prepare(client, dataset_id, [{"op": "drop_columns", "columns": ["name"]}], version=2)
    run_jobs(client, settings)

    assert response.json()["version"] == 3
    latest = versions(client, dataset_id)[0]
    assert (latest["source_version"], latest["rows"]) == (2, 48)
    assert [c["name"] for c in latest["columns"]] == ["id", "temp", "double"]


@pytest.mark.parametrize(
    ("steps", "reason"),
    [
        ([], "no_steps"),
        ([{"op": "cast", "column": "nope", "to": "text"}], "unknown_column"),
        (
            [{"op": "fill_missing", "column": "temp", "method": "value", "value": "abc"}],
            "bad_value",
        ),
        ([{"op": "formula", "name": "x", "expression": "name + 1"}], "formula_needs_number"),
    ],
)
def test_a_recipe_with_a_problem_is_not_saved(
    client: TestClient, settings: Settings, steps: list[dict[str, Any]], reason: str
) -> None:
    dataset_id = imported(client, settings)

    response = prepare(client, dataset_id, steps)

    assert response.status_code == 422
    body = response.json()
    assert body["code"] == "recipe.invalid"
    assert body["params"]["reason"] == reason
    assert len(versions(client, dataset_id)) == 1


def test_a_recipe_that_removes_every_row_fails_cleanly(
    client: TestClient, settings: Settings
) -> None:
    dataset_id = imported(client, settings)
    steps = [{"op": "filter", "conditions": [{"column": "id", "op": "gt", "value": "1000"}]}]
    prepare(client, dataset_id, steps)

    run_jobs(client, settings)

    new = versions(client, dataset_id)[0]
    assert (new["status"], new["error_code"]) == ("failed", "dataset.no_rows")
    assert versions(client, dataset_id)[1]["status"] == "ready"
    leftovers = list((settings.datasets_dir / str(dataset_id) / "v2").glob("*"))
    assert leftovers == []


def test_unknown_or_unready_sources_are_reported(client: TestClient, settings: Settings) -> None:
    assert prepare(client, 999, STEPS).status_code == 404

    created = client.post(
        "/api/datasets/upload",
        params={"filename": "d.csv", "project_id": project_of(client)},
        content=CSV.encode(),
    ).json()
    pending = prepare(client, created["dataset_id"], STEPS)  # the worker has not run yet
    assert pending.status_code == 409


def test_saved_recipes_can_be_listed_for_reuse(client: TestClient, settings: Settings) -> None:
    dataset_id = imported(client, settings)
    assert client.get("/api/datasets/recipes").json() == []
    prepare(client, dataset_id, STEPS)

    listed = client.get("/api/datasets/recipes").json()

    assert len(listed) == 1
    assert (listed[0]["dataset_id"], listed[0]["version"]) == (dataset_id, 2)
    assert len(listed[0]["recipe"]["steps"]) == 3


def test_a_recipe_from_one_dataset_runs_on_another(client: TestClient, settings: Settings) -> None:
    first = imported(client, settings)
    second = imported(client, settings)
    prepare(client, first, STEPS)
    run_jobs(client, settings)

    recipe = client.get("/api/datasets/recipes").json()[0]["recipe"]
    response = client.post(f"/api/datasets/{second}/versions/1/prepare", json={"recipe": recipe})
    run_jobs(client, settings)

    assert response.status_code == 202
    assert versions(client, second)[0]["rows"] == 48


def test_the_saved_parquet_holds_the_columns_in_order(
    client: TestClient, settings: Settings
) -> None:
    dataset_id = imported(client, settings)
    prepare(client, dataset_id, STEPS)
    run_jobs(client, settings)

    path = settings.datasets_dir / str(dataset_id) / "v2" / "data.parquet"
    con = duckdb.connect()
    ids = [
        r[0] for r in con.execute(f"SELECT id FROM read_parquet('{path.as_posix()}')").fetchall()
    ]
    con.close()

    assert ids == sorted(ids)
