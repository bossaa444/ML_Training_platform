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
from mltp.training.bundle import ModelBundle

ROWS = 300
FAST = {"n_estimators": 15}


def make_csv(rows: int, extra_header: str = "", extra_cell: str = "") -> str:
    head = "id,x1,x2,color,label,amount" + extra_header + "\n"
    body = "".join(
        f"{i},{(i * 37 % 100) / 10},{(i * 53 % 100) / 10},{['red', 'green', 'blue'][i % 3]},"
        f"{'big' if (i * 37 % 100) >= 50 else 'small'},{(i * 37 % 100) * 3 + (i % 4)}"
        f"{extra_cell}\n"
        for i in range(1, rows + 1)
    )
    return head + body


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        data_dir=tmp_path / "data",
        frontend_dir=tmp_path / "none",
        duckdb_memory_limit="512MB",
        duckdb_threads=2,
        train_threads=2,
        gpu="off",
        predict_chunk_rows=2048,
        predict_json_max_rows=50,
    )


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as client:
        yield client


def run_jobs(client: TestClient, settings: Settings) -> None:
    service: JobService = client.app.state.job_service  # type: ignore[attr-defined]
    worker = Worker(service, max_concurrent=1, poll_seconds=0.01, settings=settings)
    deadline = time.monotonic() + 180
    while time.monotonic() < deadline:
        worker.run_once()
        summary = service.summary()
        if summary["queued"] == 0 and summary["running"] == 0:
            return
        time.sleep(0.02)
    raise AssertionError("jobs did not finish")


def upload(client: TestClient, settings: Settings, name: str, csv: str) -> int:
    params = {"filename": name, "project_id": project_of(client)}
    response = client.post("/api/datasets/upload", params=params, content=csv.encode())
    assert response.status_code == 202
    run_jobs(client, settings)
    return int(response.json()["dataset_id"])


def train(client: TestClient, settings: Settings, dataset_id: int, **body: Any) -> int:
    payload = {
        "dataset_id": dataset_id,
        "target": "label",
        "model": "random_forest",
        "params": FAST,
        **body,
    }
    response = client.post("/api/runs", json=payload)
    assert response.status_code == 202, response.text
    run_jobs(client, settings)
    return int(response.json()["run_id"])


@pytest.fixture
def dataset_id(client: TestClient, settings: Settings) -> int:
    return upload(client, settings, "plant.csv", make_csv(ROWS))


@pytest.fixture
def run_id(client: TestClient, settings: Settings, dataset_id: int) -> int:
    return train(client, settings, dataset_id, features=["x1", "x2", "color"])


def rows_of(csv: str, count: int) -> list[dict[str, Any]]:
    lines = csv.strip().split("\n")
    names = lines[0].split(",")
    return [dict(zip(names, line.split(","), strict=True)) for line in lines[1 : count + 1]]


def read_csv(path: Path) -> Any:
    con = duckdb.connect()
    try:
        return con.execute(f"SELECT * FROM read_csv('{path.as_posix()}')").df()  # noqa: S608
    finally:
        con.close()


# ---- what a model needs, and a few rows as JSON ------------------------------------------------


def test_a_model_says_what_it_needs_and_gives(client: TestClient, run_id: int) -> None:
    body = client.get(f"/api/models/{run_id}").json()

    assert body["task"] == "classification" and body["target"] == "label"
    assert body["classes"] == ["big", "small"]
    assert {(f["name"], f["role"]) for f in body["features"]} == {
        ("x1", "numeric"),
        ("x2", "numeric"),
        ("color", "categorical"),
    }
    assert len(body["sha256"]) == 64 and body["bytes"] > 0


def test_json_predictions_are_right_and_can_carry_probabilities(
    client: TestClient, run_id: int
) -> None:
    rows = rows_of(make_csv(ROWS), 40)

    body = client.post(
        f"/api/models/{run_id}/predict", json={"rows": rows, "probabilities": True}
    ).json()

    right = sum(p == r["label"] for p, r in zip(body["predictions"], rows, strict=True))
    assert right / len(rows) > 0.9
    assert body["classes"] == ["big", "small"]
    assert all(abs(sum(p) - 1) < 1e-4 for p in body["probabilities"])


def test_text_where_a_number_belongs_is_read_and_a_blank_is_filled_in(
    client: TestClient, run_id: int
) -> None:
    exact = {"x1": 9.5, "x2": 2.0, "color": "red"}
    as_text = {"x1": "9.5", "x2": "2.0", "color": "red"}
    blank = {"x1": 9.5, "x2": None, "color": "red"}
    junk = {"x1": 9.5, "x2": "n/a", "color": 7}

    body = client.post(
        f"/api/models/{run_id}/predict", json={"rows": [exact, as_text, blank, junk]}
    ).json()

    assert body["predictions"][0] == body["predictions"][1]
    assert len(body["predictions"]) == 4  # a blank or a junk value does not stop the rest


def test_a_missing_column_is_named_and_extra_columns_are_ignored(
    client: TestClient, run_id: int
) -> None:
    refused = client.post(f"/api/models/{run_id}/predict", json={"rows": [{"x1": 1.0}]})

    assert refused.status_code == 422
    assert refused.json() == {
        "code": "training.missing_columns",
        "params": {"columns": ["x2", "color"]},
    }
    ok = client.post(
        f"/api/models/{run_id}/predict",
        json={"rows": [{"x1": 1.0, "x2": 2.0, "color": "red", "unrelated": "?"}]},
    )
    assert ok.status_code == 200


def test_requests_that_cannot_be_served_are_refused_clearly(
    client: TestClient, settings: Settings, dataset_id: int, run_id: int
) -> None:
    too_many = client.post(
        f"/api/models/{run_id}/predict", json={"rows": [{"x1": 1, "x2": 1, "color": "red"}] * 51}
    )
    assert too_many.status_code == 422
    assert too_many.json() == {"code": "training.too_many_rows", "params": {"max": 50}}
    assert client.post(f"/api/models/{run_id}/predict", json={"rows": []}).status_code == 422
    assert client.get("/api/models/999").status_code == 404

    waiting = client.post(
        "/api/runs", json={"dataset_id": dataset_id, "target": "label", "model": "decision_tree"}
    ).json()["run_id"]  # queued, not trained yet
    response = client.get(f"/api/models/{waiting}")
    assert response.status_code == 409
    assert response.json()["code"] == "training.model_unavailable"

    regression = train(client, settings, dataset_id, target="amount", model="ridge", params={})
    body = client.post(
        f"/api/models/{regression}/predict",
        json={"rows": [{"x1": 1, "x2": 1, "color": "red", "id": 1, "label": "big"}]},
    ).json()
    assert isinstance(body["predictions"][0], float) and body["classes"] is None
    no_proba = client.post(
        f"/api/models/{regression}/predict",
        json={
            "rows": [{"x1": 1, "x2": 1, "color": "red", "id": 1, "label": "big"}],
            "probabilities": True,
        },
    )
    assert no_proba.json()["code"] == "training.no_probabilities"


# ---- the model file ----------------------------------------------------------------------------


def test_the_model_file_can_be_downloaded_with_its_fingerprint(
    client: TestClient, run_id: int
) -> None:
    response = client.get(f"/api/models/{run_id}/download")

    assert response.status_code == 200
    assert (
        response.headers["X-Model-SHA256"] == client.get(f"/api/models/{run_id}").json()["sha256"]
    )
    assert "run-" in response.headers["content-disposition"]
    assert len(response.content) > 0


def test_a_model_file_that_was_changed_is_refused_not_loaded(
    client: TestClient, settings: Settings, run_id: int
) -> None:
    (settings.runs_dir / str(run_id) / "model.joblib").write_bytes(b"not the model")

    for url in (f"/api/models/{run_id}", f"/api/models/{run_id}/download"):
        response = client.get(url)
        assert response.status_code == 409
        assert response.json()["code"] == "training.model_corrupt"
    assert (
        client.post(f"/api/models/{run_id}/predict", json={"rows": [{"x1": 1}]}).status_code == 409
    )


# ---- a whole table in the background -----------------------------------------------------------


def test_a_new_file_is_scored_in_pieces_and_matches_the_json_answers(
    client: TestClient,
    settings: Settings,
    run_id: int,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    rows = 5000  # more than one 2,048-row chunk
    csv = make_csv(rows)
    new_id = upload(client, settings, "new.csv", csv)
    seen: list[int] = []
    original = ModelBundle.predict

    def spy(self: ModelBundle, frame: Any) -> list[Any]:
        seen.append(len(frame))
        return original(self, frame)

    monkeypatch.setattr(ModelBundle, "predict", spy)

    started = client.post(
        f"/api/models/{run_id}/predict-batch", json={"dataset_id": new_id, "probabilities": True}
    )
    assert started.status_code == 202
    job_id = started.json()["job_id"]
    run_jobs(client, settings)

    job = client.get(f"/api/jobs/{job_id}").json()
    assert job["status"] == "succeeded", job
    assert job["result"]["rows"] == rows
    assert job["result"]["peak_memory_mb"] > 0
    assert job["result"]["prediction_column"] == "prediction"
    assert max(seen[-3:]) <= 2048 and len(seen[-3:]) == 3  # never more than a chunk at once
    download = client.get(f"/api/predictions/{job_id}/download")
    assert download.status_code == 200
    assert download.headers["content-type"].startswith("text/csv")
    target = settings.tmp_dir / "out.csv"
    target.write_bytes(download.content)
    table = read_csv(target)
    assert len(table) == rows
    assert list(table["id"]) == list(range(1, rows + 1))  # the order of the file is kept
    assert {"prediction", "probability_big", "probability_small"} <= set(table.columns)
    assert (table["prediction"] == table["label"]).mean() > 0.9
    assert (table["probability_big"] + table["probability_small"]).sub(1).abs().max() < 1e-4

    sample = rows_of(csv, 25)
    online = client.post(f"/api/models/{run_id}/predict", json={"rows": sample}).json()
    assert list(table["prediction"][:25]) == online["predictions"]


def test_the_result_can_be_parquet_and_does_not_overwrite_a_column(
    client: TestClient, settings: Settings, run_id: int
) -> None:
    csv = make_csv(ROWS, ",prediction", ",kept")
    new_id = upload(client, settings, "has_prediction.csv", csv)

    job_id = client.post(
        f"/api/models/{run_id}/predict-batch", json={"dataset_id": new_id, "format": "parquet"}
    ).json()["job_id"]
    run_jobs(client, settings)

    result = client.get(f"/api/jobs/{job_id}").json()["result"]
    assert result["prediction_column"] == "prediction_2"
    path = settings.tmp_dir / "out.parquet"
    path.write_bytes(client.get(f"/api/predictions/{job_id}/download").content)
    con = duckdb.connect()
    table = con.execute(f"SELECT * FROM read_parquet('{path.as_posix()}')").df()  # noqa: S608
    con.close()
    assert set(table["prediction"]) == {"kept"}
    assert set(table["prediction_2"]) <= {"big", "small"}


def test_a_file_with_other_columns_is_refused_before_any_work_is_queued(
    client: TestClient, settings: Settings, run_id: int
) -> None:
    other = upload(client, settings, "other.csv", "a,b\n" + "1,2\n" * 30)
    before = client.get("/api/jobs/summary").json()

    response = client.post(f"/api/models/{run_id}/predict-batch", json={"dataset_id": other})

    assert response.status_code == 422
    assert response.json()["code"] == "training.missing_columns"
    assert response.json()["params"]["columns"] == ["x1", "x2", "color"]
    assert client.get("/api/jobs/summary").json() == before
    assert (
        client.post(f"/api/models/{run_id}/predict-batch", json={"dataset_id": 999}).status_code
        == 404
    )


def test_a_result_is_only_served_for_a_finished_prediction_job(
    client: TestClient, settings: Settings, dataset_id: int, run_id: int
) -> None:
    waiting = client.post(
        f"/api/models/{run_id}/predict-batch", json={"dataset_id": dataset_id}
    ).json()["job_id"]
    assert client.get(f"/api/predictions/{waiting}/download").status_code == 409
    assert client.get("/api/predictions/999/download").status_code == 404
    other_job = client.post(
        "/api/jobs",
        json={"type": "sleep", "params": {"seconds": 0}, "project_id": project_of(client)},
    ).json()
    assert client.get(f"/api/predictions/{other_job['id']}/download").status_code == 404

    run_jobs(client, settings)
    assert client.get(f"/api/predictions/{waiting}/download").status_code == 200


# ---- comparing runs ----------------------------------------------------------------------------


def test_runs_can_be_filtered_and_sorted_by_a_score(
    client: TestClient, settings: Settings, dataset_id: int
) -> None:
    strong = train(client, settings, dataset_id, model="random_forest")
    weak = train(  # a colour says little about the size, so this one scores low
        client, settings, dataset_id, model="decision_tree", params={}, features=["color"]
    )
    failed = client.post(
        "/api/runs",
        json={
            "dataset_id": dataset_id,
            "target": "label",
            "model": "knn",
            "features": ["color"],
            "params": {"n_neighbors": 5},
        },
    ).json()["run_id"]
    client.post(f"/api/jobs/{client.get(f'/api/runs/{failed}').json()['job']['id']}/cancel")
    run_jobs(client, settings)

    def ids(**query: Any) -> list[int]:
        body = client.get("/api/runs", params=query)
        assert body.status_code == 200, body.text
        return [r["id"] for r in body.json()["items"]]

    assert ids(sort="accuracy") == [strong, weak, failed]  # a run with no score is last
    assert ids(sort="accuracy", desc="false") == [weak, strong, failed]
    assert ids(status="succeeded", sort="accuracy", desc="false") == [weak, strong]
    assert ids(model="decision_tree") == [weak]
    assert ids(status="cancelled") == [failed]
    assert ids() == [failed, weak, strong]  # newest first by default
    assert client.get("/api/runs", params={"sort": "metrics; drop"}).status_code == 422
    assert client.get("/api/runs", params={"status": "weird"}).status_code == 422
