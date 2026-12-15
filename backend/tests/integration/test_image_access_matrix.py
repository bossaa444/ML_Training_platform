"""Endpoint x role matrix for the image endpoints, with logins on.

One project has an owner, an editor, a viewer and an outsider (in no project, not an admin).
Every new or changed image endpoint is called by each of them:

* read endpoints: owner, editor and viewer are let in; the outsider gets exactly the answer a
  request for an id that does not exist gets (same status, same code).
* edit endpoints: owner and editor are let in; the viewer gets 403 ``auth.forbidden``; the
  outsider gets the not-found answer.
* ``/api/files/folders`` belongs to no project: it is open to anyone who may edit somewhere, so
  owner and editor are let in and viewer and outsider get 403.

Calls that delete something act on a throwaway copy made for that one call. For the heavy edit
calls (train, batch predict, import) it is enough that the answer is the expected "accepted".
"""

import io
import itertools
import time
import zipfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import Any

import pytest

pytest.importorskip("torch")
pytest.importorskip("torchvision")

from fastapi.testclient import TestClient  # noqa: E402
from PIL import Image  # noqa: E402

from mltp.datasets.service import DatasetService  # noqa: E402
from mltp.jobs.service import JobService  # noqa: E402
from mltp.jobs.worker import Worker  # noqa: E402
from mltp.main import create_app  # noqa: E402
from mltp.settings import Settings  # noqa: E402
from mltp.training.service import TrainingService  # noqa: E402

PASSWORD = "correct horse battery"  # noqa: S105 - a made-up password for the tests
COLORS = {"blue": (20, 40, 220), "red": (220, 30, 30)}
FAST = {"pretrained": False, "epochs": 1, "batch_size": 8, "img_size": 64}
MISSING = 999999
FORBIDDEN = "auth.forbidden"
CALLERS = ("owner", "editor", "viewer", "outsider")


def png(color: tuple[int, int, int]) -> bytes:
    buffer = io.BytesIO()
    Image.new("RGB", (32, 32), color).save(buffer, format="PNG")
    return buffer.getvalue()


def shades(label: str, n: int) -> tuple[int, int, int]:
    r, g, b = COLORS[label]
    return min(255, r + n), min(255, g + n), min(255, b + n)


def zip_bytes() -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as zf:
        for label in COLORS:
            for n in range(4):
                zf.writestr(f"{label}/{n}.png", png(shades(label, n)))
    return buffer.getvalue()


@pytest.fixture(scope="module")
def settings(tmp_path_factory: pytest.TempPathFactory) -> Settings:
    base = tmp_path_factory.mktemp("image_matrix")
    folder = base / "files" / "pets"
    for label in COLORS:
        for n in range(4):
            target = folder / label / f"{n}.png"
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(png(shades(label, n)))
    return Settings(
        data_dir=base / "data",
        frontend_dir=base / "none",
        files_dirs=[base / "files"],
        auth_enabled=True,
        session_hours=2,
        login_max_failures=100,
        login_window_minutes=15,
        duckdb_memory_limit="512MB",
        duckdb_threads=2,
        train_threads=2,
        image_workers=0,
        gpu="off",
        pretrained_dir=base / "pretrained",
    )


@pytest.fixture(scope="module")
def client(settings: Settings) -> Iterator[TestClient]:
    with TestClient(create_app(settings)) as client:
        yield client


def session_of(app_client: TestClient, name: str) -> TestClient:
    other = TestClient(app_client.app)
    response = other.post("/api/auth/login", json={"username": name, "password": PASSWORD})
    assert response.status_code == 200, response.text
    return other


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


class World:
    """One project; an image dataset, a trained image model and a finished batch prediction."""

    def __init__(self, client: TestClient, settings: Settings) -> None:
        self.client = client
        self.counter = itertools.count(1)
        made = client.post("/api/auth/setup", json={"username": "boss", "password": PASSWORD})
        assert made.status_code == 201
        ids: dict[str, int] = {}
        for name in ("olga", "edda", "vera", "nora"):
            user = client.post("/api/users", json={"username": name, "password": PASSWORD})
            assert user.status_code == 201, user.text
            ids[name] = int(user.json()["id"])
        self.callers: dict[str, TestClient] = {
            "owner": session_of(client, "olga"),
            "editor": session_of(client, "edda"),
            "viewer": session_of(client, "vera"),
            "outsider": session_of(client, "nora"),
        }
        project = self.callers["owner"].post("/api/projects", json={"name": "Pictures"})
        assert project.status_code == 201, project.text
        self.project_id = int(project.json()["id"])
        for name, role in (("edda", "editor"), ("vera", "viewer")):
            added = self.callers["owner"].post(
                f"/api/projects/{self.project_id}/members",
                json={"user_id": ids[name], "role": role},
            )
            assert added.status_code == 201, added.text

        editor = self.callers["editor"]
        uploaded = editor.post(
            "/api/datasets/upload-images",
            params={"filename": "pics.zip", "project_id": self.project_id},
            content=zip_bytes(),
        )
        assert uploaded.status_code == 202, uploaded.text
        self.dataset_id = int(uploaded.json()["dataset_id"])
        run_jobs(client, settings)

        created = editor.post(
            "/api/runs",
            json={
                "dataset_id": self.dataset_id,
                "target": "label",
                "model": "custom_cnn",
                "params": FAST,
            },
        )
        assert created.status_code == 202, created.text
        self.run_id = int(created.json()["run_id"])
        self.experiment_id = int(created.json()["experiment_id"])
        run_jobs(client, settings)
        assert editor.get(f"/api/runs/{self.run_id}").json()["status"] == "succeeded"

        batch = editor.post(
            f"/api/models/{self.run_id}/predict-batch", json={"dataset_id": self.dataset_id}
        )
        assert batch.status_code == 202, batch.text
        self.job_id = int(batch.json()["job_id"])
        run_jobs(client, settings)
        assert editor.get(f"/api/jobs/{self.job_id}").json()["status"] == "succeeded"

    # ---- throwaway copies ------------------------------------------------------------

    @property
    def training(self) -> TrainingService:
        return TrainingService(self.client.app.state.engine)  # type: ignore[attr-defined]

    def make_dataset(self) -> int:
        service = DatasetService(self.client.app.state.engine)  # type: ignore[attr-defined]
        dataset_id, version_id = service.create_upload(
            name=f"copy {next(self.counter)}",
            original_filename="copy.zip",
            source_bytes=1,
            raw_path="",
            encoding_choice="auto",
            project_id=self.project_id,
            kind="image",
        )
        service.mark_failed(version_id, "dataset.test", None)  # nothing is running for it
        return dataset_id

    def make_experiment(self) -> int:
        number = next(self.counter)
        return self.training.experiment_for(self.dataset_id, f"target{number}", f"copy {number}")

    def make_run(self) -> int:
        run_id = self.training.create_run(
            experiment_id=self.make_experiment(),
            dataset_version=1,
            model_id="custom_cnn",
            task="image_classification",
            task_guessed=False,
            target="label",
            features=[],
            params={},
            test_size=0.2,
            seed=1,
            use_gpu=False,
        )
        self.training.mark_failed(run_id, "training.test")
        return run_id

    def fresh(self, resource: str) -> int:
        makers: dict[str, Callable[[], int]] = {
            "dataset": self.make_dataset,
            "run": self.make_run,
            "experiment": self.make_experiment,
        }
        return makers[resource]()

    def main(self, resource: str) -> int:
        return {
            "project": self.project_id,
            "dataset": self.dataset_id,
            "run": self.run_id,
            "experiment": self.experiment_id,
            "job": self.job_id,
            "none": 0,
        }[resource]


@pytest.fixture(scope="module")
def world(client: TestClient, settings: Settings) -> World:
    return World(client, settings)


# ---- the table ---------------------------------------------------------------------------

Built = tuple[str, dict[str, Any]]  # url and extra request arguments


@dataclass(frozen=True)
class Case:
    """One endpoint. ``build`` turns the id of the main resource (or of a missing one) into the
    request; ``fresh`` says the call destroys the resource, so it gets a throwaway copy."""

    method: str
    template: str
    kind: str  # read, edit or somewhere
    resource: str  # which id goes into the request
    build: Callable[[World, int], Built]
    ok: frozenset[int] = frozenset({200})
    fresh: bool = False

    @property
    def label(self) -> str:
        return f"{self.method} {self.template}"


def plain(template: str, **extra: Any) -> Callable[[World, int], Built]:
    return lambda w, rid: (template.format(id=rid), dict(extra))


def upload_images(w: World, rid: int) -> Built:
    return "/api/datasets/upload-images", {
        "params": {"filename": "n.zip", "project_id": rid},
        "content": zip_bytes(),
    }


def import_images(w: World, rid: int) -> Built:
    body = {"project_id": rid, "name": "from folder", "root": 0, "path": "pets"}
    return "/api/datasets/import-images", {"json": body}


def run_create(w: World, rid: int) -> Built:
    body = {"dataset_id": rid, "target": "label", "model": "custom_cnn", "params": FAST}
    return "/api/runs", {"json": body}


def predict_batch(w: World, rid: int) -> Built:
    return f"/api/models/{rid}/predict-batch", {"json": {"dataset_id": w.dataset_id}}


IMAGE = "/api/datasets/{id}/versions/1/image"
ACCEPTED = frozenset({202})
DELETED = frozenset({204})

CASES: list[Case] = [
    Case("POST", "/api/datasets/upload-images", "edit", "project", upload_images, ACCEPTED),
    Case("POST", "/api/datasets/import-images", "edit", "project", import_images, ACCEPTED),
    Case("GET", "/api/files/folders", "somewhere", "none", plain("/api/files/folders")),
    Case("GET", IMAGE, "read", "dataset", plain(IMAGE, params={"path": "0/1.png"})),
    Case("POST", "/api/runs", "edit", "dataset", run_create, ACCEPTED),
    Case("GET", "/api/models/{id}", "read", "run", plain("/api/models/{id}")),
    Case("POST", "/api/models/{id}/predict-image", "read", "run",
         plain("/api/models/{id}/predict-image", content=png(COLORS["red"]))),
    Case("POST", "/api/models/{id}/predict-batch", "edit", "run", predict_batch, ACCEPTED),
    Case("GET", "/api/predictions/{id}/download", "read", "job",
         plain("/api/predictions/{id}/download")),
    Case("DELETE", "/api/datasets/{id}", "edit", "dataset", plain("/api/datasets/{id}"),
         DELETED, fresh=True),
    Case("DELETE", "/api/experiments/{id}", "edit", "experiment",
         plain("/api/experiments/{id}"), DELETED, fresh=True),
    Case("DELETE", "/api/runs/{id}", "edit", "run", plain("/api/runs/{id}"), DELETED, fresh=True),
]  # fmt: skip

PAIRS = list(itertools.product(CASES, CALLERS))


@pytest.mark.parametrize(("case", "caller"), PAIRS, ids=[f"{c.label} [{w}]" for c, w in PAIRS])
def test_image_endpoint_by_role(world: World, case: Case, caller: str) -> None:
    who = world.callers[caller]
    rid = world.fresh(case.resource) if case.fresh else world.main(case.resource)
    url, kwargs = case.build(world, rid)

    response = who.request(case.method, url, **kwargs)

    if case.kind == "somewhere":
        if caller in ("owner", "editor"):
            assert response.status_code in case.ok, (response.status_code, response.text)
        else:
            assert response.status_code == 403, (response.status_code, response.text)
            assert response.json()["code"] == FORBIDDEN
        return
    if caller == "outsider":
        missing_url, missing_kwargs = case.build(world, MISSING)
        missing = who.request(case.method, missing_url, **missing_kwargs)
        assert missing.status_code == 404, (missing.status_code, missing.text)
        assert response.status_code == missing.status_code, response.text
        assert response.json()["code"] == missing.json()["code"]
        assert missing.json()["code"] != FORBIDDEN
        return
    if case.kind == "edit" and caller == "viewer":
        assert response.status_code == 403, (response.status_code, response.text)
        assert response.json()["code"] == FORBIDDEN
        return
    assert response.status_code in case.ok, (response.status_code, response.text)
