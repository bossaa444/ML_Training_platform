"""Using a trained image model: one image, a whole image dataset, and the refusals around them.

One tiny model (three solid-colour classes) is trained once for the whole file."""

import io
import time
import zipfile
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("torch")
pytest.importorskip("torchvision")

import duckdb  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

from conftest import project_of  # noqa: E402
from mltp.datasets.service import DatasetService  # noqa: E402
from mltp.jobs.service import JobService  # noqa: E402
from mltp.jobs.worker import Worker  # noqa: E402
from mltp.main import create_app  # noqa: E402
from mltp.settings import Settings  # noqa: E402

COLORS = {"blue": (20, 40, 220), "green": (30, 200, 40), "red": (220, 30, 30)}
PER_CLASS = 12
FAST = {"pretrained": False, "epochs": 5, "batch_size": 8, "img_size": 64}
MAX_IMAGE = 4096


def png(color: tuple[int, int, int], size: int = 32) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (size, size), color).save(buffer, format="PNG")
    return buffer.getvalue()


def make_zip(path: Path, files: dict[str, bytes]) -> Path:
    with zipfile.ZipFile(path, "w") as zf:
        for name, data in files.items():
            zf.writestr(name, data)
    return path


def run_jobs(client: TestClient, settings: Settings) -> None:
    service: JobService = client.app.state.job_service  # type: ignore[attr-defined]
    worker = Worker(service, max_concurrent=1, poll_seconds=0.01, settings=settings)
    deadline = time.monotonic() + 240
    while time.monotonic() < deadline:
        worker.run_once()
        summary = service.summary()
        if summary["queued"] == 0 and summary["running"] == 0:
            return
        time.sleep(0.05)
    raise AssertionError("jobs did not finish")


def image_dataset(
    client: TestClient, settings: Settings, files: dict[str, bytes], name: str, folder: Path
) -> int:
    archive = make_zip(folder / f"{name}.zip", files)
    engine = client.app.state.engine  # type: ignore[attr-defined]
    dataset_id, version_id = DatasetService(engine).create_upload(
        name=name,
        original_filename="images.zip",
        source_bytes=1,
        raw_path="",
        encoding_choice="auto",
        project_id=project_of(client),
        kind="image",
    )
    JobService(engine).enqueue(
        "ingest_images",
        {"version_id": version_id, "source": {"kind": "zip", "path": str(archive)}},
        project_id=project_of(client),
    )
    run_jobs(client, settings)
    return dataset_id


def labeled_files() -> dict[str, bytes]:
    return {
        f"{label}/{n}.png": png(tuple(min(255, c + n) for c in color))  # type: ignore[arg-type]
        for label, color in COLORS.items()
        for n in range(PER_CLASS)
    }


def read_csv(path: Path) -> Any:
    con = duckdb.connect()
    try:
        return con.execute(f"SELECT * FROM read_csv('{path.as_posix()}')").df()  # noqa: S608
    finally:
        con.close()


def finish_batch(
    client: TestClient, settings: Settings, run_id: int, **body: Any
) -> dict[str, Any]:
    created = client.post(f"/api/models/{run_id}/predict-batch", json=body)
    assert created.status_code == 202, created.text
    run_jobs(client, settings)
    job: dict[str, Any] = client.get(f"/api/jobs/{created.json()['job_id']}").json()
    return job


class World:
    def __init__(self, client: TestClient, settings: Settings, folder: Path) -> None:
        self.client = client
        self.settings = settings
        self.folder = folder
        self.labeled_id = image_dataset(client, settings, labeled_files(), "labeled", folder)
        self.flat_id = image_dataset(
            client,
            settings,
            {f"{n}.png": png((n * 10, 20, 30)) for n in range(4)},
            "flat",
            folder,
        )
        csv = "x,label\n" + "".join(f"{i},{'a' if i % 2 else 'b'}\n" for i in range(40))
        uploaded = client.post(
            "/api/datasets/upload",
            params={"filename": "t.csv", "project_id": project_of(client)},
            content=csv.encode(),
        )
        assert uploaded.status_code == 202
        self.table_id = int(uploaded.json()["dataset_id"])
        run_jobs(client, settings)
        self.image_run = self.train(self.labeled_id, "custom_cnn", params=FAST, seed=5)
        self.table_run = self.train(self.table_id, "decision_tree", features=["x"])

    def train(self, dataset_id: int, model: str, **body: Any) -> int:
        created = self.client.post(
            "/api/runs",
            json={"dataset_id": dataset_id, "target": "label", "model": model, **body},
        )
        assert created.status_code == 202, created.text
        run_jobs(self.client, self.settings)
        run_id = int(created.json()["run_id"])
        run = self.client.get(f"/api/runs/{run_id}").json()
        assert run["status"] == "succeeded", run["error_code"]
        return run_id


@pytest.fixture(scope="module")
def settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    root = tmp_path_factory.mktemp("image_serving")
    return Settings(
        data_dir=root / "data",
        frontend_dir=root / "none",
        duckdb_memory_limit="512MB",
        duckdb_threads=2,
        train_threads=2,
        image_workers=0,
        gpu="off",
        pretrained_dir=root / "pretrained",
        predict_image_max_bytes=MAX_IMAGE,
        predict_image_chunk_rows=8,  # several chunks even for a small dataset
    )


@pytest.fixture(scope="module")
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as client:
        yield client


@pytest.fixture(scope="module")
def world(
    client: TestClient, settings: Settings, tmp_path_factory: pytest.TempPathFactory
) -> World:
    return World(client, settings, tmp_path_factory.mktemp("zips"))


def predict_image(client: TestClient, run_id: int, data: bytes, **params: Any) -> Any:
    return client.post(f"/api/models/{run_id}/predict-image", params=params, content=data)


# ---- model info --------------------------------------------------------------------------------


def test_an_image_model_says_what_it_is(client: TestClient, world: World) -> None:
    body = client.get(f"/api/models/{world.image_run}").json()

    assert body["kind"] == "image" and body["task"] == "image_classification"
    assert body["classes"] == ["blue", "green", "red"]
    assert body["img_size"] == 64
    assert body["features"] == [] and body["target"] == "label"
    assert body["bytes"] > 0 and len(body["sha256"]) == 64


def test_a_table_model_keeps_its_fields_and_has_kind_table(
    client: TestClient, world: World
) -> None:
    body = client.get(f"/api/models/{world.table_run}").json()

    assert body["kind"] == "table" and body["img_size"] is None
    assert [f["name"] for f in body["features"]] == ["x"]
    assert body["classes"] == ["a", "b"]


# ---- one image ---------------------------------------------------------------------------------


@pytest.mark.parametrize("label", sorted(COLORS))
def test_a_solid_image_gets_its_colour_as_the_top_class(
    client: TestClient, world: World, label: str
) -> None:
    response = predict_image(client, world.image_run, png(COLORS[label], 48))

    assert response.status_code == 200, response.text
    body = response.json()
    assert body["top"][0]["label"] == label
    assert body["classes"] == 3
    assert body["model"]["run_id"] == world.image_run and body["model"]["model_id"] == "custom_cnn"
    assert abs(sum(t["probability"] for t in body["top"]) - 1.0) < 1e-5  # default top_k is 3
    probabilities = [t["probability"] for t in body["top"]]
    assert probabilities == sorted(probabilities, reverse=True)


def test_top_k_is_limited_to_1_through_50_and_to_the_class_count(
    client: TestClient, world: World
) -> None:
    data = png(COLORS["red"])

    assert len(predict_image(client, world.image_run, data, top_k=1).json()["top"]) == 1
    assert len(predict_image(client, world.image_run, data, top_k=50).json()["top"]) == 3
    for bad in (0, 51, -1):
        assert predict_image(client, world.image_run, data, top_k=bad).status_code == 422


def test_an_image_over_the_size_limit_is_refused_with_413(client: TestClient, world: World) -> None:
    big = b"\x89PNG" + b"0" * (MAX_IMAGE + 1)

    declared = predict_image(client, world.image_run, big)
    streamed = client.post(
        f"/api/models/{world.image_run}/predict-image",
        content=iter([big[:3000], big[3000:]]),  # no Content-Length: counted while reading
    )

    for response in (declared, streamed):
        assert response.status_code == 413
        assert response.json()["code"] == "image.too_large"


def test_bytes_that_are_not_an_image_are_refused_with_422(client: TestClient, world: World) -> None:
    buffer = io.BytesIO()
    Image.new("RGB", (8, 8)).save(buffer, format="GIF")
    for data in (b"", b"this is not an image", buffer.getvalue(), png((1, 2, 3))[:40]):
        response = predict_image(client, world.image_run, data)

        assert response.status_code == 422, data[:10]
        assert response.json()["code"] == "image.unreadable"


def test_the_wrong_kind_of_model_is_refused_in_both_directions(
    client: TestClient, world: World
) -> None:
    tabular = client.post(f"/api/models/{world.image_run}/predict", json={"rows": [{"x": 1}]})
    image = predict_image(client, world.table_run, png((1, 2, 3)))

    for response in (tabular, image):
        assert response.status_code == 409
        assert response.json()["code"] == "training.wrong_model_kind"


def test_an_unknown_run_is_404(client: TestClient, world: World) -> None:
    response = predict_image(client, 99999, png((1, 2, 3)))

    assert response.status_code == 404
    assert response.json()["code"] == "training.run_not_found"


def test_the_model_file_can_be_downloaded(client: TestClient, world: World) -> None:
    response = client.get(f"/api/models/{world.image_run}/download")

    assert response.status_code == 200
    assert response.headers["X-Model-SHA256"]
    assert ".pt" in response.headers["content-disposition"]


# ---- a whole dataset ---------------------------------------------------------------------------


def test_a_labeled_dataset_is_scored_into_a_csv(client: TestClient, world: World) -> None:
    job = finish_batch(client, world.settings, world.image_run, dataset_id=world.labeled_id)

    assert job["status"] == "succeeded", job
    result = job["result"]
    assert result["rows"] == 3 * PER_CLASS and result["errors"] == 0
    assert result["columns"] == [
        "path",
        "label",
        "prediction",
        "probability",
        "probability_blue",
        "probability_green",
        "probability_red",
        "error",
    ]
    downloaded = client.get(f"/api/predictions/{job['id']}/download")
    assert downloaded.status_code == 200 and downloaded.headers["content-type"].startswith(
        "text/csv"
    )
    frame = read_csv(world.settings.predictions_dir / f"{job['id']}.csv")
    assert list(frame.columns) == result["columns"]
    assert len(frame) == 3 * PER_CLASS
    assert frame["error"].isna().all()
    assert (frame["prediction"] == frame["label"]).mean() >= 0.8
    total = frame[["probability_blue", "probability_green", "probability_red"]].sum(axis=1)
    assert ((total - 1).abs() < 1e-6).all()
    assert (
        frame["probability"]
        == frame[[c for c in frame if c.startswith("probability_")]].max(axis=1)
    ).all()


def test_an_unlabeled_dataset_has_no_label_column_and_can_be_parquet(
    client: TestClient, world: World
) -> None:
    job = finish_batch(
        client, world.settings, world.image_run, dataset_id=world.flat_id, format="parquet"
    )

    assert job["status"] == "succeeded", job
    assert job["result"]["rows"] == 4 and "label" not in job["result"]["columns"]
    path = world.settings.predictions_dir / f"{job['id']}.parquet"
    con = duckdb.connect()
    try:
        names = [
            r[0]
            for r in con.execute(
                f"DESCRIBE SELECT * FROM read_parquet('{path.as_posix()}')"
            ).fetchall()
        ]  # noqa: S608
    finally:
        con.close()
    assert names[0] == "path" and "label" not in names and names[-1] == "error"
    assert client.get(f"/api/predictions/{job['id']}/download").status_code == 200


def test_an_unreadable_image_becomes_an_error_row_and_the_job_succeeds(
    client: TestClient, world: World
) -> None:
    files = {f"{label}/{n}.png": png(COLORS[label]) for label in ("red", "blue") for n in range(3)}
    dataset_id = image_dataset(client, world.settings, files, "to_break", world.folder)
    images = world.settings.datasets_dir / str(dataset_id) / "v1" / "images"
    victim = next(images.glob("0/*.png"))
    victim.write_bytes(b"garbage, not a png")

    job = finish_batch(client, world.settings, world.image_run, dataset_id=dataset_id)

    assert job["status"] == "succeeded", job
    assert job["result"]["rows"] == 6 and job["result"]["errors"] == 1
    frame = read_csv(world.settings.predictions_dir / f"{job['id']}.csv")
    broken = frame[frame["error"].notna()]
    assert len(broken) == 1 and broken.iloc[0]["error"] == "image.unreadable"
    assert broken["prediction"].isna().all() and broken["probability"].isna().all()
    assert frame["error"].notna().sum() == 1


def test_a_batch_can_be_cancelled(client: TestClient, world: World) -> None:
    created = client.post(
        f"/api/models/{world.image_run}/predict-batch", json={"dataset_id": world.labeled_id}
    )
    job_id = created.json()["job_id"]

    assert client.post(f"/api/jobs/{job_id}/cancel").status_code in (200, 202)
    run_jobs(client, world.settings)

    assert client.get(f"/api/jobs/{job_id}").json()["status"] == "cancelled"
    assert not (world.settings.predictions_dir / f"{job_id}.csv").exists()
    assert client.get(f"/api/predictions/{job_id}/download").status_code == 409


def test_a_model_and_a_dataset_of_different_kinds_are_refused(
    client: TestClient, world: World
) -> None:
    pairs = [(world.image_run, world.table_id), (world.table_run, world.labeled_id)]
    for run_id, dataset_id in pairs:
        response = client.post(
            f"/api/models/{run_id}/predict-batch", json={"dataset_id": dataset_id}
        )

        assert response.status_code == 409, response.text
        assert response.json()["code"] == "training.model_not_for_dataset"
