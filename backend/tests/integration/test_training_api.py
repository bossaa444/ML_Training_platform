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

ROWS = 300
CSV = "id,x1,x2,color,label,amount\n" + "".join(
    f"{i},{(i * 37 % 100) / 10},{(i * 53 % 100) / 10},{['red', 'green', 'blue'][i % 3]},"
    f"{'big' if (i * 37 % 100) >= 50 else 'small'},{(i * 37 % 100) * 3 + (i % 4)}\n"
    for i in range(1, ROWS + 1)
)
FAST = {"n_estimators": 15}


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        data_dir=tmp_path / "data",
        frontend_dir=tmp_path / "none",
        duckdb_memory_limit="512MB",
        duckdb_threads=2,
        train_threads=2,
        gpu="off",
    )


@pytest.fixture
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as client:
        yield client


def run_jobs(client: TestClient, settings: Settings) -> None:
    service: JobService = client.app.state.job_service  # type: ignore[attr-defined]
    worker = Worker(service, max_concurrent=1, poll_seconds=0.01, settings=settings)
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline:
        worker.run_once()
        summary = service.summary()
        if summary["queued"] == 0 and summary["running"] == 0:
            return
        time.sleep(0.02)
    raise AssertionError("jobs did not finish")


@pytest.fixture
def dataset_id(client: TestClient, settings: Settings) -> int:
    response = client.post(
        "/api/datasets/upload",
        params={"filename": "plant.csv", "project_id": project_of(client)},
        content=CSV.encode(),
    )
    assert response.status_code == 202
    run_jobs(client, settings)
    return int(response.json()["dataset_id"])


def start(client: TestClient, dataset_id: int, **body: Any) -> Any:
    payload = {"dataset_id": dataset_id, "target": "label", "model": "random_forest", **body}
    return client.post("/api/runs", json=payload)


# ---- the catalog and helpers -----------------------------------------------------------------


def test_models_endpoint_lists_parameters_and_defaults_from_the_config_file(
    client: TestClient,
) -> None:
    models = client.get("/api/training/models", params={"task": "regression"}).json()

    ids = {m["id"] for m in models}
    assert {"xgboost", "lightgbm", "catboost", "neural_network", "ridge"} <= ids
    assert "logistic_regression" not in ids
    forest = next(m for m in models if m["id"] == "random_forest")
    assert forest["defaults"]["regression"]["n_estimators"] == 100
    assert any(p["name"] == "max_depth" for p in forest["params"]["regression"])

    assert client.get("/api/training/models", params={"task": "images"}).status_code == 422


def test_recommend_endpoint(client: TestClient) -> None:
    body = client.post(
        "/api/training/recommend",
        json={"rows": 500, "has_categorical": True, "task": "classification"},
    ).json()

    assert body["data_size"] == "small"
    assert body["models"][0] == "catboost"


def test_system_endpoint_reports_the_gpu_mode_and_libraries(client: TestClient) -> None:
    body = client.get("/api/training/system").json()

    assert body["gpu_mode"] == "off"
    assert body["cpu_count"] >= 1
    assert "scikit-learn" in body["libraries"]
    assert isinstance(body["gpus"], list)


def test_the_kind_of_problem_is_suggested_from_the_target(
    client: TestClient, dataset_id: int
) -> None:
    def suggest(target: str) -> dict[str, Any]:
        return client.post(
            "/api/training/suggest-task", json={"dataset_id": dataset_id, "target": target}
        ).json()

    assert suggest("label")["task"] == "classification"
    assert suggest("x1")["task"] == "regression"
    assert suggest("color")["distinct"] == 3
    assert (
        client.post(
            "/api/training/suggest-task", json={"dataset_id": dataset_id, "target": "nope"}
        ).status_code
        == 422
    )


# ---- a run from request to result ------------------------------------------------------------


def test_a_run_is_queued_trained_and_scored(
    client: TestClient, settings: Settings, dataset_id: int
) -> None:
    created = start(client, dataset_id, params=FAST, seed=3)

    assert created.status_code == 202
    ids = created.json()
    assert ids["task"] == "classification" and ids["task_guessed"] is True
    queued = client.get(f"/api/runs/{ids['run_id']}").json()
    assert queued["status"] == "queued"
    assert queued["params"]["n_estimators"] == 15
    assert queued["seed"] == 3 and queued["test_size"] == 0.2

    run_jobs(client, settings)

    run = client.get(f"/api/runs/{ids['run_id']}").json()
    assert run["status"] == "succeeded"
    assert run["metrics"]["accuracy"] > 0.9
    assert run["report"]["confusion_matrix"]["labels"] == ["big", "small"]
    assert run["report"]["importance"]["items"][0]["feature"] in ("x1", "amount", "id")
    assert run["data_info"]["rows_used"] == ROWS
    assert run["model_info"]["device"] == "cpu"
    assert "model_path" not in run and "path" not in str(run["model_info"].keys())
    assert (settings.runs_dir / str(ids["run_id"]) / "model.joblib").is_file()
    assert client.get(f"/api/jobs/{ids['job_id']}").json()["status"] == "succeeded"


def test_the_same_seed_gives_the_same_scores_through_the_whole_system(
    client: TestClient, settings: Settings, dataset_id: int
) -> None:
    first = start(client, dataset_id, params=FAST, seed=9).json()["run_id"]
    second = start(client, dataset_id, params=FAST, seed=9).json()["run_id"]
    run_jobs(client, settings)

    one, two = (client.get(f"/api/runs/{i}").json() for i in (first, second))

    assert one["metrics"] == two["metrics"]
    assert one["report"] == two["report"]


def test_runs_on_one_dataset_and_target_share_an_experiment(
    client: TestClient, settings: Settings, dataset_id: int
) -> None:
    a = start(client, dataset_id, params=FAST).json()
    b = start(client, dataset_id, model="decision_tree").json()
    c = start(client, dataset_id, target="amount", model="ridge").json()

    assert a["experiment_id"] == b["experiment_id"] != c["experiment_id"]
    assert c["task"] == "regression"
    run_jobs(client, settings)

    listed = client.get("/api/runs", params={"experiment_id": a["experiment_id"]}).json()
    assert listed["total"] == 2
    assert all("report" not in item for item in listed["items"])
    assert {i["model_id"] for i in listed["items"]} == {"random_forest", "decision_tree"}
    experiments = client.get("/api/experiments").json()
    assert experiments["total"] == 2
    assert {e["run_count"] for e in experiments["items"]} == {1, 2}
    one = client.get(f"/api/experiments/{a['experiment_id']}").json()
    assert one["target"] == "label"
    assert client.get("/api/experiments/999").status_code == 404
    assert one["project_id"] == project_of(client)
    assert client.get("/api/runs", params={"project_id": 999}).json()["total"] == 0
    assert client.get("/api/experiments", params={"project_id": 999}).json()["total"] == 0


def test_a_regression_run_gives_its_own_kind_of_report(
    client: TestClient, settings: Settings, dataset_id: int
) -> None:
    run_id = start(client, dataset_id, target="amount", model="ridge", task="regression").json()[
        "run_id"
    ]
    run_jobs(client, settings)

    run = client.get(f"/api/runs/{run_id}").json()

    assert run["task_guessed"] is False
    assert run["metrics"]["r2"] > 0.9
    assert {"residuals", "importance"} <= set(run["report"])
    assert "confusion_matrix" not in run["report"]


def test_a_run_that_fails_keeps_a_reason_the_interface_can_translate(
    client: TestClient, settings: Settings, dataset_id: int
) -> None:
    run_id = start(client, dataset_id, target="color", task="regression").json()["run_id"]
    run_jobs(client, settings)

    run = client.get(f"/api/runs/{run_id}").json()

    assert run["status"] == "failed"
    assert run["error_code"] == "training.target_not_numeric"
    assert run["error_params"] == {"column": "color"}
    assert not (settings.runs_dir / str(run_id) / "model.joblib").exists()


def test_a_queued_run_can_be_cancelled_through_its_job(
    client: TestClient, settings: Settings, dataset_id: int
) -> None:
    created = start(client, dataset_id, params=FAST).json()

    assert client.post(f"/api/jobs/{created['job_id']}/cancel").status_code in (200, 202)
    run_jobs(client, settings)

    run = client.get(f"/api/runs/{created['run_id']}").json()
    assert run["status"] == "cancelled"
    assert run["metrics"] is None


# ---- what is refused -------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("body", "code"),
    [
        ({"model": "deep_magic"}, "training.unknown_model"),
        ({"model": "logistic_regression", "task": "regression"}, "training.model_not_for_task"),
        ({"params": {"nope": 1}}, "training.unknown_param"),
        ({"params": {"n_estimators": 10**9}}, "training.param_out_of_range"),
        ({"params": {"max_depth": "deep"}}, "training.param_invalid"),
        ({"target": "nope"}, "training.unknown_column"),
        ({"features": ["nope"]}, "training.unknown_column"),
        ({"features": ["label"]}, "training.no_features"),
    ],
)
def test_a_bad_request_is_refused_with_a_code_and_queues_nothing(
    client: TestClient, dataset_id: int, body: dict[str, Any], code: str
) -> None:
    response = start(client, dataset_id, **body)

    assert response.status_code == 422
    assert response.json()["code"] == code
    assert client.get("/api/runs").json()["total"] == 0


def test_unknown_or_unready_datasets_are_reported(client: TestClient) -> None:
    assert start(client, 999).status_code == 404

    created = client.post(
        "/api/datasets/upload",
        params={"filename": "d.csv", "project_id": project_of(client)},
        content=CSV.encode(),
    ).json()
    pending = start(client, created["dataset_id"])  # the worker has not imported it yet
    assert pending.status_code == 409
    assert pending.json()["code"] == "dataset.not_ready"
    assert client.get("/api/runs/999").status_code == 404


def test_training_can_use_a_version_made_by_a_recipe(
    client: TestClient, settings: Settings, dataset_id: int
) -> None:
    steps = [{"op": "filter", "conditions": [{"column": "x1", "op": "gt", "value": "2"}]}]
    client.post(f"/api/datasets/{dataset_id}/versions/1/prepare", json={"recipe": {"steps": steps}})
    run_jobs(client, settings)

    run_id = start(client, dataset_id, params=FAST).json()["run_id"]  # the newest ready version
    run_jobs(client, settings)

    run = client.get(f"/api/runs/{run_id}").json()
    assert run["dataset_version"] == 2
    assert run["status"] == "succeeded"
    assert run["data_info"]["rows_used"] < ROWS

    first = start(client, dataset_id, params=FAST, version=1).json()["run_id"]
    run_jobs(client, settings)
    assert client.get(f"/api/runs/{first}").json()["data_info"]["rows_used"] == ROWS
